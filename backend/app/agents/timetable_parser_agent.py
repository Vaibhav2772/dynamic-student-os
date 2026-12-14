"""Multimodal Agno Timetable Parser Agent & deterministic elective/batch apply service."""

from __future__ import annotations

import re
from datetime import time
from typing import Any

from agno.media import File, Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agents.base import (
    RunnerOverride,
    extract_pdf_text_snippet,
    run_agent_with_fallback,
)
from app.models.timetable import Subject, TimetableSlot
from app.schemas.agents import (
    ParsedSubjectItem,
    ParsedTimetableSlot,
    TimetableApplyRequest,
    TimetableParseProposal,
)
from app.services.timetable_service import (
    check_enrolled_slot_overlap,
    get_or_create_profile,
    parse_hhmm,
    slugify,
)

_HHMM_RE = re.compile(r"^\d{2}:\d{2}$")


def _normalize_hhmm(raw: str) -> str | None:
    stripped = (raw or "").strip()
    if re.match(r"^\d{1}:\d{2}$", stripped):
        stripped = f"0{stripped}"
    if re.match(r"^\d{2}:\d{2}:\d{2}$", stripped):
        stripped = stripped[:5]
    if not _HHMM_RE.match(stripped):
        return None
    hh, mm = int(stripped[:2]), int(stripped[3:])
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"


def _sanitize_timetable_proposal(proposal: TimetableParseProposal) -> TimetableParseProposal:
    """Deterministically normalize codes, validate weekday bounds, and drop invalid time ranges."""
    warnings = list(proposal.warnings)
    seen_codes: dict[str, ParsedSubjectItem] = {}

    for sub in proposal.subjects:
        code = sub.code.strip().upper()
        if not code:
            continue
        if code not in seen_codes:
            seen_codes[code] = sub.model_copy(update={"code": code, "name": sub.name.strip()})

    clean_slots: list[ParsedTimetableSlot] = []
    for slot in proposal.slots:
        code = slot.subject_code.strip().upper()
        s_norm = _normalize_hhmm(slot.start_time)
        e_norm = _normalize_hhmm(slot.end_time)
        if s_norm is None or e_norm is None:
            warnings.append(
                f"Dropped slot for {code} with invalid time format ({slot.start_time}-{slot.end_time})."
            )
            continue
        if e_norm <= s_norm:
            warnings.append(
                f"Dropped slot for {code} where end_time ({e_norm}) <= start_time ({s_norm})."
            )
            continue
        if not (0 <= slot.day_of_week <= 6):
            warnings.append(f"Dropped slot for {code} with invalid day_of_week={slot.day_of_week}.")
            continue
        if code not in seen_codes:
            seen_codes[code] = ParsedSubjectItem(code=code, name=code)

        clean_slots.append(
            slot.model_copy(
                update={
                    "subject_code": code,
                    "start_time": s_norm,
                    "end_time": e_norm,
                    "room": slot.room.strip() if slot.room else None,
                    "batch_filter": slot.batch_filter.strip() if slot.batch_filter else None,
                }
            )
        )

    return TimetableParseProposal(
        subjects=list(seen_codes.values()),
        slots=clean_slots,
        warnings=warnings,
        summary=proposal.summary
        or f"Extracted {len(seen_codes)} subject(s) and {len(clean_slots)} timetable slot(s).",
    )


def parse_timetable_with_agent(
    *,
    raw_text: str = "",
    file_bytes: bytes | None = None,
    filename: str | None = None,
    mime_type: str | None = None,
    runner_override: RunnerOverride | None = None,
) -> tuple[TimetableParseProposal, str]:
    """
    Parse a master department timetable from raw text, CSV/JSON paste, PDF, or screenshot image.
    Returns `(sanitized_proposal, model_used)`.
    """
    images: list[Image] | None = None
    files: list[File] | None = None
    extracted_pdf_text = ""

    resolved_mime = (mime_type or "").strip().lower()
    fname = (filename or "timetable_upload").strip()

    if file_bytes:
        if resolved_mime == "application/pdf" or fname.lower().endswith(".pdf"):
            files = [File(content=file_bytes, mime_type="application/pdf", filename=fname)]
            extracted_pdf_text = extract_pdf_text_snippet(file_bytes)
        elif resolved_mime.startswith("image/") or fname.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp")
        ):
            img_mime = resolved_mime if resolved_mime.startswith("image/") else "image/png"
            images = [Image(content=file_bytes, mime_type=img_mime)]
        else:
            # Plain text / CSV / JSON file upload
            try:
                decoded = file_bytes.decode("utf-8", errors="ignore")
                raw_text = f"{raw_text}\n{decoded}".strip()
            except Exception:
                pass

    prompt_parts = [
        "Extract every subject and weekly timetable slot from the provided department timetable.",
        "Use day_of_week integers: 0=Monday, 1=Tuesday, 2=Wednesday, 3=Thursday, 4=Friday, 5=Saturday, 6=Sunday.",
        "Use strict 24-hour HH:MM strings for start_time and end_time (e.g., '09:00', '14:30').",
        "Mark optional electives with is_elective=true and set batch_filter (e.g., 'B1', 'B2') when a lab/tutorial applies to a specific batch.",
    ]
    if raw_text.strip():
        prompt_parts.append(f"\n--- RAW TIMETABLE TEXT ---\n{raw_text.strip()[:12000]}")
    if extracted_pdf_text:
        prompt_parts.append(f"\n--- EXTRACTED PDF TEXT ---\n{extracted_pdf_text}")
    if images:
        prompt_parts.append("\nAn image of the timetable grid is attached. Read every cell carefully.")
    if files:
        prompt_parts.append(f"\nA timetable PDF file ('{fname}') is attached.")

    prompt = "\n".join(prompt_parts)

    raw_proposal, model_used = run_agent_with_fallback(
        name="TimetableParserAgent",
        description="Parses college master timetables (PDF, image, or text) into structured subjects and weekly slots.",
        instructions=[
            "You are a precise academic timetable extraction agent.",
            "Return only verified rows matching the TimetableParseProposal Pydantic schema.",
            "Preserve subject codes exactly in uppercase without spaces if unambiguous (e.g. CS301).",
            "Do not invent classes or drop parallel lab batches; flag uncertain cells in warnings.",
        ],
        prompt=prompt,
        output_schema=TimetableParseProposal,
        images=images,
        files=files,
        runner_override=runner_override,
    )
    sanitized = _sanitize_timetable_proposal(raw_proposal)
    return sanitized, model_used


def apply_parsed_timetable(db: Session, payload: TimetableApplyRequest) -> dict[str, Any]:
    """
    Deterministically upsert parsed subjects and non-overlapping timetable slots.
    Respects user's selected `enrolled_subject_codes` and `enrolled_lab_batch`.
    """
    profile = get_or_create_profile(db)
    if payload.enrolled_lab_batch is not None:
        profile.enrolled_lab_batch = payload.enrolled_lab_batch.strip() or None

    enrolled_filter = (
        {c.strip().upper() for c in payload.enrolled_subject_codes}
        if payload.enrolled_subject_codes is not None
        else None
    )

    if payload.replace_existing_slots:
        db.execute(delete(TimetableSlot))
        db.commit()

    subject_by_code: dict[str, Subject] = {
        s.code.upper(): s for s in db.scalars(select(Subject)).all()
    }
    created_subjects = 0
    updated_subjects = 0

    for item in payload.subjects:
        code = item.code.strip().upper()
        is_enrolled = (code in enrolled_filter) if enrolled_filter is not None else True
        if code in subject_by_code:
            sub = subject_by_code[code]
            sub.name = item.name.strip() or sub.name
            sub.credits = item.credits
            sub.is_elective = item.is_elective
            if enrolled_filter is not None:
                sub.is_enrolled = is_enrolled
            if item.lab_batch:
                sub.lab_batch = item.lab_batch.strip()
            updated_subjects += 1
        else:
            base_slug = slugify(f"{code}-{item.name}")
            slug = base_slug
            idx = 1
            while db.scalars(select(Subject).where(Subject.slug == slug)).first() is not None:
                slug = f"{base_slug}-{idx}"
                idx += 1
            sub = Subject(
                code=code,
                name=item.name.strip() or code,
                slug=slug,
                credits=item.credits,
                is_elective=item.is_elective,
                is_enrolled=is_enrolled,
                lab_batch=item.lab_batch.strip() if item.lab_batch else None,
            )
            db.add(sub)
            db.flush()
            subject_by_code[code] = sub
            created_subjects += 1

    # Also update enrollment flag on any pre-existing subjects when an explicit selection was passed
    if enrolled_filter is not None:
        for code, sub in subject_by_code.items():
            sub.is_enrolled = code in enrolled_filter

    created_slots = 0
    skipped_conflicts: list[dict[str, Any]] = []

    for sl in payload.slots:
        code = sl.subject_code.strip().upper()
        sub = subject_by_code.get(code)
        if sub is None:
            continue
        start_t = parse_hhmm(sl.start_time, time(9, 0))
        end_t = parse_hhmm(sl.end_time, time(10, 0))
        if end_t <= start_t:
            skipped_conflicts.append(
                {"subject_code": code, "reason": f"Invalid range {sl.start_time}-{sl.end_time}"}
            )
            continue

        if sub.is_enrolled:
            conflict = check_enrolled_slot_overlap(
                db,
                day_of_week=sl.day_of_week,
                start_time=start_t,
                end_time=end_t,
                batch_filter=sl.batch_filter,
            )
            if conflict is not None:
                skipped_conflicts.append(
                    {
                        "subject_code": code,
                        "day_of_week": sl.day_of_week,
                        "time": f"{sl.start_time}-{sl.end_time}",
                        "reason": (
                            f"Overlaps enrolled {conflict.subject.code} "
                            f"({conflict.start_time.strftime('%H:%M')}-{conflict.end_time.strftime('%H:%M')})"
                        ),
                    }
                )
                continue

        db.add(
            TimetableSlot(
                subject_id=sub.id,
                day_of_week=sl.day_of_week,
                start_time=start_t,
                end_time=end_t,
                slot_type=sl.slot_type,
                room=sl.room,
                batch_filter=sl.batch_filter,
            )
        )
        db.flush()
        created_slots += 1

    db.commit()
    return {
        "applied": True,
        "created_subjects": created_subjects,
        "updated_subjects": updated_subjects,
        "created_slots": created_slots,
        "skipped_conflicts": skipped_conflicts,
    }
