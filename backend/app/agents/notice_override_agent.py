"""Notice & Circular Quick-Drop Agno Agent + 1-click deterministic override applier."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from agno.media import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agents.base import RunnerOverride, run_agent_with_fallback
from app.integrations.google_calendar import upsert_academic_event_to_gcal
from app.models.routine import AcademicEvent
from app.models.timetable import ScheduleOverride, Subject, TimetableSlot
from app.schemas.agents import (
    NoticeOverrideApplyRequest,
    NoticeOverrideProposal,
    ProposedScheduleOverride,
)
from app.services.scheduler_service import generate_day_schedule
from app.services.timetable_service import DAY_NAMES, get_or_create_profile


def _build_notice_context_block(db: Session, ref_date: date) -> str:
    profile = get_or_create_profile(db)
    subjects = db.scalars(
        select(Subject).where(Subject.is_enrolled.is_(True)).order_by(Subject.code.asc())
    ).all()
    slots = db.scalars(
        select(TimetableSlot)
        .join(Subject, TimetableSlot.subject_id == Subject.id)
        .options(joinedload(TimetableSlot.subject))
        .where(Subject.is_enrolled.is_(True))
        .order_by(TimetableSlot.day_of_week.asc(), TimetableSlot.start_time.asc())
    ).all()

    calendar_lines = [
        f"- {(ref_date + timedelta(days=i)).isoformat()} ({DAY_NAMES[(ref_date + timedelta(days=i)).weekday()]})"
        + (" [TODAY]" if i == 0 else (" [TOMORROW]" if i == 1 else ""))
        for i in range(10)
    ]
    subject_lines = [f"- {s.code}: {s.name}" for s in subjects]
    slot_lines = [
        f"- slot_id={sl.id} | {DAY_NAMES[sl.day_of_week]} {sl.start_time.strftime('%H:%M')}-{sl.end_time.strftime('%H:%M')} | "
        f"{sl.subject.code} ({sl.slot_type}) | room={sl.room or 'TBD'} | batch={sl.batch_filter or 'All'}"
        for sl in slots
    ]

    return (
        f"Reference Date (today): {ref_date.isoformat()} ({DAY_NAMES[ref_date.weekday()]})\n"
        f"User Enrolled Lab Batch: {profile.enrolled_lab_batch or 'All'}\n\n"
        "Upcoming Calendar Dates:\n"
        + "\n".join(calendar_lines)
        + "\n\nEnrolled Subjects:\n"
        + ("\n".join(subject_lines) if subject_lines else "- (none yet)")
        + "\n\nActive Weekly Timetable Slots:\n"
        + ("\n".join(slot_lines) if slot_lines else "- (none yet)")
    )


def parse_notice_with_agent(
    db: Session,
    *,
    notice_text: str = "",
    image_bytes: bytes | None = None,
    mime_type: str | None = None,
    reference_date: date | None = None,
    runner_override: RunnerOverride | None = None,
) -> tuple[NoticeOverrideProposal, str]:
    """
    Parse WhatsApp/email circulars or notice screenshots against enrolled subjects & slots
    to produce structured ScheduleOverride proposals awaiting 1-click user confirmation.
    """
    ref_date = reference_date or date.today()
    context_block = _build_notice_context_block(db, ref_date)

    images: list[Image] | None = None
    if image_bytes:
        img_mime = (mime_type or "image/png").strip().lower()
        if not img_mime.startswith("image/"):
            img_mime = "image/png"
        images = [Image(content=image_bytes, mime_type=img_mime)]

    prompt_parts = [
        context_block,
        "\n--- NOTICE / CIRCULAR TO PARSE ---",
        notice_text.strip() if notice_text.strip() else "(See attached notice screenshot image.)",
        "\nExtract every actionable schedule change (cancel, reschedule, holiday, room_change) as ISO dates YYYY-MM-DD.",
    ]

    raw_proposal, model_used = run_agent_with_fallback(
        name="NoticeOverrideAgent",
        description="Extracts structured ScheduleOverride proposals from informal college notices and screenshots.",
        instructions=[
            "You convert unstructured college notices, WhatsApp messages, and email circulars into exact ScheduleOverride entries.",
            "Resolve relative dates ('today', 'tomorrow', 'this Friday', 'Monday') strictly using the provided Reference Date and Upcoming Calendar Dates.",
            "Match subject names/abbreviations (e.g. 'COA', 'OS', 'DBMS') to the exact enrolled subject_code and slot_id from Active Weekly Timetable Slots when unambiguous.",
            "For full-day university/dept holidays, use action='holiday' with slot_id=null and subject_code=null.",
            "For extra or shifted classes, use action='reschedule' and populate new_start_time / new_end_time in 24-hour HH:MM format.",
        ],
        prompt="\n".join(prompt_parts),
        output_schema=NoticeOverrideProposal,
        images=images,
        runner_override=runner_override,
    )
    return raw_proposal, model_used


def _resolve_override_subject(db: Session, ov: ProposedScheduleOverride) -> Subject | None:
    if ov.subject_code:
        sub = db.scalars(
            select(Subject).where(Subject.code == ov.subject_code.strip().upper())
        ).first()
        if sub:
            return sub
    if ov.slot_id is not None:
        slot = db.get(TimetableSlot, ov.slot_id)
        if slot:
            return db.get(Subject, slot.subject_id)
    return None


def apply_notice_overrides(
    db: Session, payload: NoticeOverrideApplyRequest
) -> dict[str, Any]:
    """
    Confirm and persist ScheduleOverride rows, recompute each affected day's adaptive schedule,
    and mirror holiday overrides to AcademicEvent + Google Calendar (best-effort).
    """
    created_ids: list[int] = []
    affected_dates: set[date] = set()
    gcal_sync_results: list[dict[str, Any]] = []

    for ov in payload.overrides:
        try:
            ov_date = date.fromisoformat(ov.override_date.strip())
        except ValueError:
            continue

        sub = _resolve_override_subject(db, ov)
        details: dict[str, Any] = {}
        if ov.reason.strip():
            details["reason"] = ov.reason.strip()
        if ov.new_start_time:
            details["new_start_time"] = ov.new_start_time.strip()[:5]
        if ov.new_end_time:
            details["new_end_time"] = ov.new_end_time.strip()[:5]
        if ov.new_room:
            details["new_room"] = ov.new_room.strip()

        record = ScheduleOverride(
            override_date=ov_date,
            slot_id=ov.slot_id if ov.action != "holiday" else None,
            subject_id=sub.id if (sub and ov.action != "holiday") else None,
            action=ov.action,
            details=details,
            source_notice_text=payload.source_notice_text,
            is_confirmed=True,
        )
        db.add(record)
        db.flush()
        created_ids.append(record.id)
        affected_dates.add(ov_date)

        # Mirror holiday declarations into AcademicEvent + Google Calendar
        if ov.action == "holiday":
            existing_hol = db.scalars(
                select(AcademicEvent).where(
                    AcademicEvent.event_type == "holiday",
                    AcademicEvent.event_date == ov_date,
                )
            ).first()
            if existing_hol is None:
                hol_ev = AcademicEvent(
                    title=ov.reason.strip() or "Notice Holiday",
                    event_type="holiday",
                    event_date=ov_date,
                    description=payload.source_notice_text or "Confirmed via Notice Quick-Drop",
                )
                db.add(hol_ev)
                db.flush()
                gcal_res = upsert_academic_event_to_gcal(db, hol_ev)
                gcal_sync_results.append(gcal_res)

    db.commit()

    # Recompute adaptive routine & effective timetable for every affected date
    recomputed_days: list[dict[str, Any]] = []
    for d in sorted(affected_dates):
        routine = generate_day_schedule(db, d, preserve_locked=True)
        recomputed_days.append(routine.model_dump(mode="json"))

    return {
        "applied_count": len(created_ids),
        "created_override_ids": created_ids,
        "affected_dates": [d.isoformat() for d in sorted(affected_dates)],
        "recomputed_routines": recomputed_days,
        "gcal_sync": gcal_sync_results,
    }
