"""Deterministic Timetable, Elective/Batch Filtering, Overlap Check, and Day Schedule Engine."""

from __future__ import annotations

import re
from datetime import date, time
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.profile import UserProfile
from app.models.routine import AcademicEvent
from app.models.subject_hub import AttendanceLog
from app.models.timetable import ScheduleOverride, Subject, TimetableSlot
from app.schemas.timetable import (
    DayTimetableResponse,
    EffectiveDaySlot,
    ScheduleOverrideRead,
    TimetableSlotRead,
)
from app.services.wakeup_service import compute_wake_up_time

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "item"


def parse_hhmm(raw: str | time | None, fallback: time) -> time:
    if isinstance(raw, time):
        return raw
    if isinstance(raw, str) and re.match(r"^\d{2}:\d{2}(:\d{2})?$", raw.strip()):
        parts = [int(p) for p in raw.strip().split(":")]
        return time(parts[0], parts[1], parts[2] if len(parts) > 2 else 0)
    return fallback


def slot_duration_hours(start_t: time, end_t: time) -> float:
    mins = (end_t.hour * 60 + end_t.minute) - (start_t.hour * 60 + start_t.minute)
    return round(max(0, mins) / 60.0, 2)


def classify_day_weight(
    active_class_hours: float, is_holiday: bool = False
) -> Literal["Free", "Light", "Moderate", "Heavy"]:
    """
    Deterministic Day-Weight Scoring Engine:
      Free (0 hrs / holiday), Light (< 2.5 hrs), Moderate (2.5 - 4.5 hrs), Heavy (> 4.5 hrs).
    """
    if is_holiday or active_class_hours <= 0.0:
        return "Free"
    if active_class_hours < 2.5:
        return "Light"
    if active_class_hours <= 4.5:
        return "Moderate"
    return "Heavy"


def get_or_create_profile(db: Session) -> UserProfile:
    profile = db.scalars(select(UserProfile).order_by(UserProfile.id.asc())).first()
    if profile is None:
        profile = UserProfile()
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def check_enrolled_slot_overlap(
    db: Session,
    day_of_week: int,
    start_time: time,
    end_time: time,
    batch_filter: str | None = None,
    exclude_slot_id: int | None = None,
) -> TimetableSlot | None:
    """Return an overlapping enrolled TimetableSlot if one conflicts on the same day & batch."""
    stmt = (
        select(TimetableSlot)
        .join(Subject, TimetableSlot.subject_id == Subject.id)
        .options(joinedload(TimetableSlot.subject))
        .where(
            TimetableSlot.day_of_week == day_of_week,
            Subject.is_enrolled.is_(True),
        )
    )
    if exclude_slot_id is not None:
        stmt = stmt.where(TimetableSlot.id != exclude_slot_id)

    existing_slots = db.scalars(stmt).all()
    for slot in existing_slots:
        # Two slots with distinct non-null lab batch filters (e.g. B1 vs B2) run in parallel for different batches
        if batch_filter and slot.batch_filter and batch_filter != slot.batch_filter:
            continue
        if start_time < slot.end_time and end_time > slot.start_time:
            return slot
    return None


def list_timetable_slots(
    db: Session, enrolled_only: bool = False, apply_batch_filter: bool = False
) -> list[TimetableSlotRead]:
    profile = get_or_create_profile(db)
    stmt = (
        select(TimetableSlot)
        .join(Subject, TimetableSlot.subject_id == Subject.id)
        .options(joinedload(TimetableSlot.subject))
        .order_by(TimetableSlot.day_of_week.asc(), TimetableSlot.start_time.asc())
    )
    if enrolled_only:
        stmt = stmt.where(Subject.is_enrolled.is_(True))

    rows = db.scalars(stmt).all()
    results: list[TimetableSlotRead] = []
    for s in rows:
        if (
            apply_batch_filter
            and profile.enrolled_lab_batch
            and s.batch_filter
            and s.batch_filter != profile.enrolled_lab_batch
        ):
            continue
        results.append(
            TimetableSlotRead(
                id=s.id,
                subject_id=s.subject_id,
                subject_code=s.subject.code,
                subject_name=s.subject.name,
                is_elective=s.subject.is_elective,
                is_enrolled=s.subject.is_enrolled,
                day_of_week=s.day_of_week,
                start_time=s.start_time,
                end_time=s.end_time,
                slot_type=s.slot_type,
                room=s.room,
                batch_filter=s.batch_filter,
            )
        )
    return results


def get_day_timetable(db: Session, target_date: date) -> DayTimetableResponse:
    """Compute effective daily timetable after elective/batch filtering, overrides, and wake-up math."""
    profile = get_or_create_profile(db)
    dow = target_date.weekday()

    base_slots = db.scalars(
        select(TimetableSlot)
        .join(Subject, TimetableSlot.subject_id == Subject.id)
        .options(joinedload(TimetableSlot.subject))
        .where(
            TimetableSlot.day_of_week == dow,
            Subject.is_enrolled.is_(True),
        )
        .order_by(TimetableSlot.start_time.asc())
    ).all()

    filtered_slots = [
        s
        for s in base_slots
        if not (
            profile.enrolled_lab_batch
            and s.batch_filter
            and s.batch_filter != profile.enrolled_lab_batch
        )
    ]

    overrides = db.scalars(
        select(ScheduleOverride)
        .where(
            ScheduleOverride.override_date == target_date,
            ScheduleOverride.is_confirmed.is_(True),
        )
        .order_by(ScheduleOverride.id.asc())
    ).all()

    holiday_events = db.scalars(
        select(AcademicEvent).where(
            AcademicEvent.event_type == "holiday",
            AcademicEvent.event_date <= target_date,
        )
    ).all()

    is_holiday = False
    holiday_reason: str | None = None
    for ev in holiday_events:
        ev_end = ev.end_date or ev.event_date
        if ev.event_date <= target_date <= ev_end:
            is_holiday = True
            holiday_reason = ev.title
            break

    for ov in overrides:
        if ov.action == "holiday":
            is_holiday = True
            holiday_reason = ov.details.get("reason") or ov.details.get("title") or "Declared Holiday"

    # Fetch logged attendance for target_date
    att_logs = db.scalars(
        select(AttendanceLog).where(AttendanceLog.class_date == target_date)
    ).all()
    att_by_slot: dict[int, str] = {
        log.slot_id: log.status for log in att_logs if log.slot_id is not None
    }
    att_by_subject_null_slot: dict[int, str] = {
        log.subject_id: log.status for log in att_logs if log.slot_id is None
    }

    effective_slots: list[EffectiveDaySlot] = []
    handled_override_ids: set[int] = set()

    for s in filtered_slots:
        status: Literal["active", "cancelled", "rescheduled", "extra", "room_changed"] = "active"
        start_t = s.start_time
        end_t = s.end_time
        room = s.room
        sub_id = s.subject_id
        sub_code = s.subject.code
        sub_name = s.subject.name
        note: str | None = None

        if is_holiday:
            status = "cancelled"
            note = holiday_reason or "Holiday"
        else:
            for ov in overrides:
                matches_slot = ov.slot_id == s.id or (
                    ov.slot_id is None and ov.subject_id == s.subject_id
                )
                if not matches_slot:
                    continue
                handled_override_ids.add(ov.id)
                if ov.action == "cancel":
                    status = "cancelled"
                    note = ov.details.get("reason") or "Cancelled via notice"
                elif ov.action == "room_change":
                    status = "room_changed"
                    room = ov.details.get("new_room", room)
                    note = f"Moved to {room}"
                elif ov.action == "reschedule":
                    status = "rescheduled"
                    start_t = parse_hhmm(ov.details.get("new_start_time"), start_t)
                    end_t = parse_hhmm(ov.details.get("new_end_time"), end_t)
                    room = ov.details.get("new_room", room)
                    rep_sub_id = ov.details.get("replacement_subject_id")
                    if rep_sub_id:
                        rep_sub = db.get(Subject, int(rep_sub_id))
                        if rep_sub:
                            sub_id = rep_sub.id
                            sub_code = rep_sub.code
                            sub_name = rep_sub.name
                    note = ov.details.get("reason") or "Rescheduled"

        att_val = att_by_slot.get(s.id)
        effective_slots.append(
            EffectiveDaySlot(
                slot_id=s.id,
                subject_id=sub_id,
                subject_code=sub_code,
                subject_name=sub_name,
                start_time=start_t,
                end_time=end_t,
                slot_type=s.slot_type,
                room=room,
                batch_filter=s.batch_filter,
                status=status,
                override_note=note,
                attendance_status=att_val,  # type: ignore[arg-type]
            )
        )

    # Extra classes added via reschedule override that weren't tied to an existing slot on this day
    if not is_holiday:
        for ov in overrides:
            if ov.id in handled_override_ids or ov.action != "reschedule" or not ov.subject_id:
                continue
            sub = db.get(Subject, ov.subject_id)
            if not sub or not sub.is_enrolled:
                continue
            extra_start = parse_hhmm(ov.details.get("new_start_time"), time(16, 0))
            extra_end = parse_hhmm(ov.details.get("new_end_time"), time(17, 0))
            effective_slots.append(
                EffectiveDaySlot(
                    slot_id=None,
                    subject_id=sub.id,
                    subject_code=sub.code,
                    subject_name=sub.name,
                    start_time=extra_start,
                    end_time=extra_end,
                    slot_type=ov.details.get("slot_type", "lecture"),
                    room=ov.details.get("new_room"),
                    batch_filter=profile.enrolled_lab_batch,
                    status="extra",
                    override_note=ov.details.get("reason") or "Extra / Rescheduled class",
                    attendance_status=att_by_subject_null_slot.get(sub.id),  # type: ignore[arg-type]
                )
            )

    effective_slots.sort(key=lambda item: item.start_time)

    active_slots = [s for s in effective_slots if s.status != "cancelled"]
    active_hours = round(
        sum(slot_duration_hours(s.start_time, s.end_time) for s in active_slots), 2
    )
    day_weight = classify_day_weight(active_hours, is_holiday=is_holiday)

    wake_up = compute_wake_up_time(
        target_date=target_date,
        active_class_starts=[s.start_time for s in active_slots],
        prep_buffer_mins=profile.wake_up_prep_buffer_mins,
        sleep_anchor_cap_time=profile.sleep_anchor_cap_time,
        is_holiday=is_holiday,
    )

    return DayTimetableResponse(
        target_date=target_date,
        day_of_week=dow,
        day_name=DAY_NAMES[dow],
        is_holiday=is_holiday,
        holiday_reason=holiday_reason,
        active_class_hours=active_hours,
        day_weight=day_weight,
        wake_up=wake_up,
        slots=effective_slots,
        overrides=[ScheduleOverrideRead.model_validate(o) for o in overrides],
    )
