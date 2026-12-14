"""Deterministic 3-Layer Hackathon Radar Pipeline: Semantic Match + Haversine + Academic Clash."""

from __future__ import annotations

import math
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.embeddings import compute_domain_similarity
from app.integrations.google_calendar import sync_all_events_to_gcal
from app.integrations.n8n_client import dispatch_n8n_webhook
from app.models.hackathon import Hackathon
from app.models.routine import AcademicEvent, DailyScheduleBlock
from app.models.timetable import Subject
from app.schemas.hackathon import (
    HackathonActionResponse,
    HackathonIngestItem,
    HackathonRead,
)
from app.services.attendance_sgpa_service import get_subject_attendance_stats
from app.services.scheduler_service import get_day_routine
from app.services.timetable_service import get_day_timetable, get_or_create_profile

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Exact great-circle Haversine distance in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 1)


def evaluate_academic_clash(
    db: Session, start_date: date, end_date: date
) -> tuple[Literal["green", "yellow", "red"], str]:
    """
    Complete Layer-3 Academic Clash partition into Red / Yellow / Green with zero uncovered gaps:
    - RED: Overlaps an exam/practical/viva during [start_date..end_date] OR has an exam/practical/viva
           within 0–3 days after end_date.
    - YELLOW: Overlaps scheduled enrolled classes/labs (reporting per-subject Safe-Skip impact),
              OR falls on a free weekend/holiday with an exam/practical/viva within 4–7 days after end_date.
    - GREEN: Free weekend/holiday (zero lecture overlap) AND zero exam/practical/viva within 7 days after end_date.
    """
    profile = get_or_create_profile(db)
    exam_horizon = end_date + timedelta(days=7)
    exams = db.scalars(
        select(AcademicEvent).where(
            AcademicEvent.event_type.in_(["exam", "practical", "viva"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.event_date >= start_date,
            AcademicEvent.event_date <= exam_horizon,
        )
    ).all()

    direct_exam_clashes: list[str] = []
    near_0_3d_exams: list[str] = []
    near_4_7d_exams: list[str] = []

    for ev in exams:
        ev_end = ev.end_date or ev.event_date
        if ev.event_date <= end_date and ev_end >= start_date:
            direct_exam_clashes.append(f"{ev.title} ({ev.event_date.isoformat()})")
        else:
            gap_days = (ev.event_date - end_date).days
            if 0 <= gap_days <= 3:
                near_0_3d_exams.append(f"{ev.title} in {gap_days}d ({ev.event_date.isoformat()})")
            elif 4 <= gap_days <= 7:
                near_4_7d_exams.append(f"{ev.title} in {gap_days}d ({ev.event_date.isoformat()})")

    if direct_exam_clashes:
        return "red", f"Direct exam/viva clash: {', '.join(direct_exam_clashes)}."
    if near_0_3d_exams:
        return "red", f"Critical exam window (≤3 days after event): {', '.join(near_0_3d_exams)}."

    # Check lecture/lab overlap across [start_date..end_date]
    span_days = min(10, max(1, (end_date - start_date).days + 1))
    missed_slots_by_sub: dict[int, int] = {}
    for offset in range(span_days):
        cur_d = start_date + timedelta(days=offset)
        day_tt = get_day_timetable(db, cur_d)
        if day_tt.is_holiday:
            continue
        for sl in day_tt.slots:
            if sl.status != "cancelled":
                missed_slots_by_sub[sl.subject_id] = missed_slots_by_sub.get(sl.subject_id, 0) + 1

    if missed_slots_by_sub:
        impact_notes: list[str] = []
        for sub_id, cnt in missed_slots_by_sub.items():
            sub = db.get(Subject, sub_id)
            if sub is None:
                continue
            att = get_subject_attendance_stats(db, sub, profile.attendance_threshold)
            if att.safe_skips >= cnt:
                impact_notes.append(f"{sub.code} (-{cnt} cls, {att.safe_skips} safe skips)")
            else:
                impact_notes.append(
                    f"{sub.code} (-{cnt} cls, WARNING: only {att.safe_skips} safe skips)"
                )
        extra_exam = f" Also upcoming exam in 4–7d: {', '.join(near_4_7d_exams)}." if near_4_7d_exams else ""
        return "yellow", f"Overlaps classes: {'; '.join(impact_notes)}.{extra_exam}"

    if near_4_7d_exams:
        return (
            "yellow",
            f"Free dates, but exam within 4–7 days after hackathon: {', '.join(near_4_7d_exams)}.",
        )

    return "green", "Free weekend/holiday — zero lecture overlap and no exams within 7 days."


def score_and_enrich_hackathon(
    db: Session,
    hk: Hackathon,
    use_remote_embeddings: bool = False,
) -> HackathonRead:
    """Run all 3 filtering layers on a Hackathon ORM row, persist computed metrics, and return DTO."""
    profile = get_or_create_profile(db)

    # Layer 1: Semantic Domain Match minus Negative Theme Feedback penalties
    combined_text = f"{hk.title}. Themes: {', '.join(hk.themes or [])}. {hk.description or ''}"
    base_sim, _backend = compute_domain_similarity(
        profile.hackathon_domains or ["AI/ML", "Systems"],
        combined_text,
        use_remote_embeddings=use_remote_embeddings,
    )
    neg_weights = profile.negative_theme_weights or {}
    penalty = 0.0
    for theme in hk.themes or []:
        penalty += float(neg_weights.get(theme.strip().lower(), 0.0)) * 0.22
    final_score = round(max(0.0, min(100.0, (base_sim - min(0.75, penalty)) * 100.0)), 1)
    hk.domain_match_score = final_score

    # Layer 2: Haversine Geo Distance & Travel Radius
    within_radius = True
    if hk.mode == "online":
        hk.distance_km = 0.0
        within_radius = True
    elif (
        hk.lat is not None
        and hk.lng is not None
        and profile.campus_lat is not None
        and profile.campus_lng is not None
    ):
        dist = haversine_km(profile.campus_lat, profile.campus_lng, hk.lat, hk.lng)
        hk.distance_km = dist
        within_radius = dist <= profile.offline_travel_radius_km
    else:
        within_radius = True

    # Layer 3: Academic Clash Check (Red / Yellow / Green)
    clash_status, clash_details = evaluate_academic_clash(db, hk.start_date, hk.end_date)
    hk.clash_status = clash_status
    hk.clash_details = clash_details

    # 48h Registration Deadline Urgency Badge
    hours_to_deadline: float | None = None
    urgent_48h = False
    if hk.registration_deadline is not None:
        now_naive = datetime.now()
        dl = (
            hk.registration_deadline.astimezone().replace(tzinfo=None)
            if hk.registration_deadline.tzinfo is not None
            else hk.registration_deadline
        )
        hrs = (dl - now_naive).total_seconds() / 3600.0
        hours_to_deadline = round(hrs, 1)
        urgent_48h = 0.0 <= hrs <= 48.0

    return HackathonRead(
        id=hk.id,
        external_id=hk.external_id,
        title=hk.title,
        source_platform=hk.source_platform,
        url=hk.url,
        description=hk.description,
        themes=hk.themes or [],
        mode=hk.mode,
        city=hk.city,
        lat=hk.lat,
        lng=hk.lng,
        distance_km=hk.distance_km,
        within_travel_radius=within_radius,
        registration_deadline=hk.registration_deadline,
        hours_to_deadline=hours_to_deadline,
        deadline_urgent_48h=urgent_48h,
        start_date=hk.start_date,
        end_date=hk.end_date,
        domain_match_score=hk.domain_match_score,
        clash_status=hk.clash_status,
        clash_details=hk.clash_details,
        user_status=hk.user_status,
        google_calendar_event_id=hk.google_calendar_event_id,
    )


def _next_weekend_after(base_date: date, min_days_ahead: int) -> tuple[date, date]:
    d = base_date + timedelta(days=min_days_ahead)
    while d.weekday() != 5:  # Saturday
        d += timedelta(days=1)
    return d, d + timedelta(days=1)


def seed_sample_hackathons(db: Session, reset: bool = False) -> list[HackathonRead]:
    """Seed 7 realistic sample hackathons on first launch covering Green/Yellow/Red, Online/Nearby/Far, and 48h alerts."""
    existing = db.scalars(select(Hackathon)).all()
    if existing and not reset:
        return [score_and_enrich_hackathon(db, h) for h in existing]

    if reset:
        for h in existing:
            db.delete(h)
        db.commit()

    today = date.today()
    now = datetime.now().replace(minute=0, second=0, microsecond=0)

    # Pick concrete dates showcasing Green (far weekend), Yellow (weekday or 4-7d pre-exam), Red (exam clash)
    sat_far, sun_far = _next_weekend_after(today, 22)
    sat_mid, sun_mid = _next_weekend_after(today, 15)
    # Weekday pair next week (guaranteed lecture overlap -> Yellow)
    next_mon = today + timedelta(days=(7 - today.weekday()))
    next_tue = next_mon + timedelta(days=1)
    # Dates overlapping seeded COA exam (+9 days) -> Red!
    exam_clash_start = today + timedelta(days=8)
    exam_clash_end = today + timedelta(days=10)

    samples = [
        Hackathon(
            external_id="sample-blr-ai-systems-2026",
            title="Bengaluru Agentic AI & Systems Hack 2026",
            source_platform="devfolio",
            url="https://devfolio.co/hackathons/blr-agentic-ai",
            description="36-hour local-first AI agents, compiler tooling, and developer systems sprint in Bengaluru.",
            themes=["AI/ML", "Systems", "Developer Tools"],
            mode="offline",
            city="Bengaluru",
            lat=12.9352,  # Koramangala (~6 km from campus center)
            lng=77.6245,
            registration_deadline=now + timedelta(hours=30),  # Urgent 48h badge!
            start_date=sat_far,
            end_date=sun_far,
        ),
        Hackathon(
            external_id="sample-global-devtools-online",
            title="Open-Source Developer Tools & Local-First Jam",
            source_platform="devpost",
            url="https://devpost.com/hackathons/local-first-jam",
            description="Build offline-first web apps, SQLite sync engines, and AI developer workflows.",
            themes=["Developer Tools", "Systems", "AI/ML"],
            mode="online",
            city=None,
            registration_deadline=now + timedelta(days=5),
            start_date=sat_mid,
            end_date=sun_mid,
        ),
        Hackathon(
            external_id="sample-fintech-upi-hybrid",
            title="India FinTech & UPI Micro-Payments Sprint",
            source_platform="unstop",
            url="https://unstop.com/hackathons/upi-fintech-sprint",
            description="Design transparent student ledgers, UPI deep-link rails, and fraud analytics models.",
            themes=["FinTech", "AI/ML"],
            mode="hybrid",
            city="Bengaluru",
            lat=13.0210,  # Hebbal (~9 km)
            lng=77.5900,
            registration_deadline=now + timedelta(hours=40),  # Urgent 48h badge!
            start_date=next_mon,
            end_date=next_tue,  # Weekday -> Yellow lecture overlap with safe-skip math
        ),
        Hackathon(
            external_id="sample-mlh-weekend-exam-clash",
            title="Campus ML & Embedded Robotics Marathon",
            source_platform="mlh",
            url="https://mlh.io/events/campus-ml-robotics",
            description="Edge inference, autonomous drones, and embedded RISC-V optimization challenge.",
            themes=["AI/ML", "Systems", "Hardware"],
            mode="online",
            registration_deadline=now + timedelta(days=4),
            start_date=exam_clash_start,
            end_date=exam_clash_end,  # Clashes directly with seeded CS301 exam -> Red!
        ),
        Hackathon(
            external_id="sample-web3-mumbai-far",
            title="Mumbai DeFi & Zero-Knowledge Crypto Summit Hack",
            source_platform="devfolio",
            url="https://devfolio.co/hackathons/mumbai-zk-defi",
            description="Solidity smart contracts, NFT marketplaces, and zero-knowledge rollups in Mumbai.",
            themes=["Web3", "Crypto", "NFT"],
            mode="offline",
            city="Mumbai",
            lat=19.0760,  # ~845 km from Bengaluru -> outside default 50 km radius!
            lng=72.8777,
            registration_deadline=now + timedelta(days=10),
            start_date=sat_far,
            end_date=sun_far,
        ),
        Hackathon(
            external_id="sample-health-ai-online",
            title="MedTech Diagnostic Vision Challenge",
            source_platform="kaggle",
            url="https://kaggle.com/competitions/medtech-vision",
            description="Multimodal medical imaging classification and clinical report summarization.",
            themes=["AI/ML", "Healthcare"],
            mode="online",
            registration_deadline=now + timedelta(days=12),
            start_date=sat_far + timedelta(days=7),
            end_date=sun_far + timedelta(days=7),
        ),
        Hackathon(
            external_id="sample-web3-online-gaming",
            title="Play-to-Earn Blockchain Gaming Jam",
            source_platform="devpost",
            url="https://devpost.com/hackathons/p2e-crypto-jam",
            description="Build on-chain Web3 tokenomics and NFT game worlds.",
            themes=["Web3", "Crypto", "Gaming"],
            mode="online",
            registration_deadline=now + timedelta(days=9),
            start_date=sat_far,
            end_date=sun_far,
        ),
    ]

    db.add_all(samples)
    db.commit()

    results = [score_and_enrich_hackathon(db, h) for h in samples]
    db.commit()
    return results


def _normalize_local_naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def upsert_ingested_hackathons(
    db: Session, items: list[HackathonIngestItem]
) -> list[HackathonRead]:
    out: list[HackathonRead] = []
    for item in items:
        ext_id = (item.external_id or f"ext-{uuid.uuid4().hex[:10]}").strip()
        norm_deadline = _normalize_local_naive(item.registration_deadline)
        existing = db.scalars(
            select(Hackathon).where(Hackathon.external_id == ext_id)
        ).first()
        if existing is not None:
            hk = existing
            hk.title = item.title.strip()
            hk.source_platform = item.source_platform.strip()
            hk.url = item.url.strip()
            hk.description = item.description.strip()
            hk.themes = [t.strip() for t in item.themes if t.strip()]
            hk.mode = item.mode
            hk.city = item.city
            hk.lat = item.lat
            hk.lng = item.lng
            hk.registration_deadline = norm_deadline
            hk.start_date = item.start_date
            hk.end_date = item.end_date
        else:
            hk = Hackathon(
                external_id=ext_id,
                title=item.title.strip(),
                source_platform=item.source_platform.strip(),
                url=item.url.strip(),
                description=item.description.strip(),
                themes=[t.strip() for t in item.themes if t.strip()],
                mode=item.mode,
                city=item.city,
                lat=item.lat,
                lng=item.lng,
                registration_deadline=norm_deadline,
                start_date=item.start_date,
                end_date=item.end_date,
            )
            db.add(hk)
            db.flush()

        out.append(score_and_enrich_hackathon(db, hk))

    db.commit()
    return out


def list_scored_hackathons(
    db: Session,
    *,
    auto_seed: bool = True,
    mode: str | None = None,
    clash_status: str | None = None,
    include_ignored: bool = False,
    within_radius_only: bool = False,
    min_match_score: float = 0.0,
) -> list[HackathonRead]:
    rows = db.scalars(select(Hackathon)).all()
    if not rows and auto_seed:
        seed_sample_hackathons(db, reset=False)
        rows = db.scalars(select(Hackathon)).all()

    enriched: list[HackathonRead] = []
    for hk in rows:
        item = score_and_enrich_hackathon(db, hk, use_remote_embeddings=False)
        if not include_ignored and item.user_status == "ignored":
            continue
        if mode and item.mode != mode:
            continue
        if clash_status and item.clash_status != clash_status:
            continue
        if within_radius_only and not item.within_travel_radius:
            continue
        if item.domain_match_score < min_match_score:
            continue
        enriched.append(item)

    db.commit()
    # Rank by: registered/interested first, then green/yellow/red clash, then domain match score desc
    clash_rank = {"green": 0, "yellow": 1, "red": 2}
    status_rank = {"registered": 0, "interested": 1, "new": 2, "ignored": 3}
    enriched.sort(
        key=lambda x: (
            status_rank.get(x.user_status, 2),
            not x.within_travel_radius,
            clash_rank.get(x.clash_status, 2),
            -x.domain_match_score,
            x.start_date,
        )
    )
    return enriched


def _schedule_hackathon_prep_block(db: Session, hk: Hackathon) -> tuple[bool, str | None]:
    """Deterministically insert a conflict-free 90-min `hackathon_prep` block before `hk.start_date`."""
    existing = db.scalars(
        select(DailyScheduleBlock).where(
            DailyScheduleBlock.hackathon_id == hk.id,
            DailyScheduleBlock.block_type == "hackathon_prep",
        )
    ).first()
    if existing is not None:
        return True, (
            f"Prep block already scheduled on {existing.schedule_date.isoformat()} "
            f"({existing.start_time.strftime('%H:%M')}–{existing.end_time.strftime('%H:%M')})."
        )

    prep_date = max(date.today(), hk.start_date - timedelta(days=1))
    routine = get_day_routine(db, prep_date, auto_generate_if_empty=True)

    # Find first 90-min conflict-free slot between 09:00 and 22:30
    occupied = sorted(
        [
            (b.start_time.hour * 60 + b.start_time.minute, b.end_time.hour * 60 + b.end_time.minute)
            for b in routine.blocks
            if b.status != "moved"
        ]
    )
    cursor = 9 * 60
    chosen_start: int | None = None
    for s_m, e_m in occupied:
        if s_m - cursor >= 90:
            chosen_start = cursor
            break
        cursor = max(cursor, e_m)
    if chosen_start is None and (22 * 60 + 30) - cursor >= 90:
        chosen_start = cursor
    if chosen_start is None:
        chosen_start = 21 * 60

    end_m = min(23 * 60 + 55, chosen_start + 90)
    blk = DailyScheduleBlock(
        schedule_date=prep_date,
        start_time=time(chosen_start // 60, chosen_start % 60),
        end_time=time(end_m // 60, end_m % 60),
        block_type="hackathon_prep",
        title=f"Hackathon Prep: {hk.title}",
        hackathon_id=hk.id,
        status="planned",
        notes=f"Auto-scheduled via 'I'm In' for {hk.url}",
    )
    db.add(blk)
    db.flush()
    return True, (
        f"Scheduled 90m prep block on {prep_date.isoformat()} "
        f"({blk.start_time.strftime('%H:%M')}–{blk.end_time.strftime('%H:%M')})."
    )


def apply_hackathon_action(
    db: Session,
    hackathon_id: int,
    action: Literal["interested", "registered", "ignored", "new"],
) -> HackathonActionResponse:
    hk = db.get(Hackathon, hackathon_id)
    if hk is None:
        raise HTTPException(status_code=404, detail="Hackathon not found")

    hk.user_status = action
    prep_created = False
    prep_summary: str | None = None
    neg_updated: dict[str, float] = {}
    gcal_synced = False
    n8n_dispatched = False

    if action == "registered":
        prep_created, prep_summary = _schedule_hackathon_prep_block(db, hk)
        db.commit()
        gcal_res = sync_all_events_to_gcal(db)
        gcal_synced = bool(gcal_res.get("synced"))
        hook_res = dispatch_n8n_webhook(
            channel="hackathon_alert",
            event_name="hackathon.registered",
            payload={
                "hackathon_id": hk.id,
                "title": hk.title,
                "url": hk.url,
                "start_date": hk.start_date.isoformat(),
                "end_date": hk.end_date.isoformat(),
                "registration_deadline": (
                    hk.registration_deadline.isoformat() if hk.registration_deadline else None
                ),
            },
        )
        n8n_dispatched = bool(hook_res.get("dispatched"))

    elif action == "ignored":
        profile = get_or_create_profile(db)
        weights = dict(profile.negative_theme_weights or {})
        for theme in hk.themes or []:
            key = theme.strip().lower()
            if key:
                weights[key] = round(float(weights.get(key, 0.0)) + 1.0, 2)
        profile.negative_theme_weights = weights
        neg_updated = weights
        db.commit()

        # Re-score all remaining hackathons immediately so similar tracks down-rank
        all_hks = db.scalars(select(Hackathon)).all()
        for other in all_hks:
            score_and_enrich_hackathon(db, other, use_remote_embeddings=False)
        db.commit()
    else:
        db.commit()

    refreshed = score_and_enrich_hackathon(db, hk, use_remote_embeddings=False)
    db.commit()
    return HackathonActionResponse(
        hackathon=refreshed,
        prep_block_created=prep_created,
        prep_block_summary=prep_summary,
        negative_weights_updated=neg_updated,
        gcal_synced=gcal_synced,
        n8n_dispatched=n8n_dispatched,
    )
