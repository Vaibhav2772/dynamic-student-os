"""Timetable, Elective/Batch Filtering, Dynamic Wake-Up, and Schedule Override Routes."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.timetable import ScheduleOverride, Subject, TimetableSlot
from app.schemas.timetable import (
    DayTimetableResponse,
    EnrollmentFilterUpdate,
    ScheduleOverrideCreate,
    ScheduleOverrideRead,
    TimetableSlotCreate,
    TimetableSlotRead,
    TimetableSlotUpdate,
)
from app.services.timetable_service import (
    check_enrolled_slot_overlap,
    get_day_timetable,
    get_or_create_profile,
    list_timetable_slots,
)

router = APIRouter(prefix="/api/timetable", tags=["timetable"])


@router.get("/slots", response_model=list[TimetableSlotRead])
def get_slots(
    enrolled_only: bool = Query(default=False),
    apply_batch_filter: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[TimetableSlotRead]:
    return list_timetable_slots(
        db, enrolled_only=enrolled_only, apply_batch_filter=apply_batch_filter
    )


@router.post("/slots", response_model=TimetableSlotRead, status_code=201)
def create_slot(
    payload: TimetableSlotCreate, db: Session = Depends(get_db)
) -> TimetableSlotRead:
    subject = db.get(Subject, payload.subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    if subject.is_enrolled:
        conflict = check_enrolled_slot_overlap(
            db,
            day_of_week=payload.day_of_week,
            start_time=payload.start_time,
            end_time=payload.end_time,
            batch_filter=payload.batch_filter,
        )
        if conflict is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Overlaps enrolled slot {conflict.subject.code} "
                    f"({conflict.start_time.strftime('%H:%M')}–{conflict.end_time.strftime('%H:%M')})"
                ),
            )

    slot = TimetableSlot(**payload.model_dump())
    db.add(slot)
    db.commit()
    db.refresh(slot)

    return TimetableSlotRead(
        id=slot.id,
        subject_id=slot.subject_id,
        subject_code=subject.code,
        subject_name=subject.name,
        is_elective=subject.is_elective,
        is_enrolled=subject.is_enrolled,
        day_of_week=slot.day_of_week,
        start_time=slot.start_time,
        end_time=slot.end_time,
        slot_type=slot.slot_type,
        room=slot.room,
        batch_filter=slot.batch_filter,
    )


@router.put("/slots/{slot_id}", response_model=TimetableSlotRead)
def update_slot(
    slot_id: int, payload: TimetableSlotUpdate, db: Session = Depends(get_db)
) -> TimetableSlotRead:
    slot = db.scalars(
        select(TimetableSlot)
        .options(joinedload(TimetableSlot.subject))
        .where(TimetableSlot.id == slot_id)
    ).first()
    if slot is None:
        raise HTTPException(status_code=404, detail="Timetable slot not found")

    updates = payload.model_dump(exclude_unset=True)
    new_sub_id = updates.get("subject_id", slot.subject_id)
    new_dow = updates.get("day_of_week", slot.day_of_week)
    new_start = updates.get("start_time", slot.start_time)
    new_end = updates.get("end_time", slot.end_time)
    new_batch = updates.get("batch_filter", slot.batch_filter)

    if new_end <= new_start:
        raise HTTPException(status_code=422, detail="end_time must be after start_time")

    subject = db.get(Subject, new_sub_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    if subject.is_enrolled:
        conflict = check_enrolled_slot_overlap(
            db,
            day_of_week=new_dow,
            start_time=new_start,
            end_time=new_end,
            batch_filter=new_batch,
            exclude_slot_id=slot.id,
        )
        if conflict is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Overlaps enrolled slot {conflict.subject.code} "
                    f"({conflict.start_time.strftime('%H:%M')}–{conflict.end_time.strftime('%H:%M')})"
                ),
            )

    for k, v in updates.items():
        setattr(slot, k, v)
    db.commit()
    db.refresh(slot)

    return TimetableSlotRead(
        id=slot.id,
        subject_id=slot.subject_id,
        subject_code=subject.code,
        subject_name=subject.name,
        is_elective=subject.is_elective,
        is_enrolled=subject.is_enrolled,
        day_of_week=slot.day_of_week,
        start_time=slot.start_time,
        end_time=slot.end_time,
        slot_type=slot.slot_type,
        room=slot.room,
        batch_filter=slot.batch_filter,
    )


@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    slot = db.get(TimetableSlot, slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail="Timetable slot not found")
    db.delete(slot)
    db.commit()
    return {"deleted": True}


@router.put("/enrollment")
def update_enrollment_filter(
    payload: EnrollmentFilterUpdate, db: Session = Depends(get_db)
) -> dict[str, object]:
    profile = get_or_create_profile(db)
    profile.enrolled_lab_batch = payload.enrolled_lab_batch

    enrolled_set = set(payload.enrolled_subject_ids)
    all_subjects = db.scalars(select(Subject)).all()
    for sub in all_subjects:
        sub.is_enrolled = sub.id in enrolled_set

    db.commit()
    return {
        "updated": True,
        "enrolled_subject_ids": sorted(enrolled_set),
        "enrolled_lab_batch": profile.enrolled_lab_batch,
    }


@router.get("/day/{target_date}", response_model=DayTimetableResponse)
def get_effective_day(
    target_date: date, db: Session = Depends(get_db)
) -> DayTimetableResponse:
    return get_day_timetable(db, target_date)


@router.get("/week", response_model=list[DayTimetableResponse])
def get_effective_week(
    start_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[DayTimetableResponse]:
    ref = start_date or date.today()
    monday = ref - timedelta(days=ref.weekday())
    return [get_day_timetable(db, monday + timedelta(days=offset)) for offset in range(7)]


@router.get("/overrides", response_model=list[ScheduleOverrideRead])
def list_overrides(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ScheduleOverrideRead]:
    stmt = select(ScheduleOverride).order_by(
        ScheduleOverride.override_date.desc(), ScheduleOverride.id.desc()
    )
    if start_date:
        stmt = stmt.where(ScheduleOverride.override_date >= start_date)
    if end_date:
        stmt = stmt.where(ScheduleOverride.override_date <= end_date)
    rows = db.scalars(stmt).all()
    return [ScheduleOverrideRead.model_validate(r) for r in rows]


@router.post("/overrides", response_model=ScheduleOverrideRead, status_code=201)
def create_override(
    payload: ScheduleOverrideCreate, db: Session = Depends(get_db)
) -> ScheduleOverrideRead:
    from app.models.routine import DailyScheduleBlock
    from app.services.scheduler_service import generate_day_schedule

    ov = ScheduleOverride(**payload.model_dump())
    db.add(ov)
    db.commit()
    db.refresh(ov)

    if ov.is_confirmed:
        has_blocks = db.scalars(
            select(DailyScheduleBlock).where(
                DailyScheduleBlock.schedule_date == ov.override_date
            )
        ).first()
        if has_blocks is not None:
            generate_day_schedule(db, ov.override_date, preserve_locked=True)

    return ScheduleOverrideRead.model_validate(ov)


@router.post("/overrides/{override_id}/confirm", response_model=ScheduleOverrideRead)
def confirm_override(
    override_id: int, db: Session = Depends(get_db)
) -> ScheduleOverrideRead:
    from app.services.scheduler_service import generate_day_schedule

    ov = db.get(ScheduleOverride, override_id)
    if ov is None:
        raise HTTPException(status_code=404, detail="Schedule override not found")
    ov.is_confirmed = True
    db.commit()
    db.refresh(ov)
    generate_day_schedule(db, ov.override_date, preserve_locked=True)
    return ScheduleOverrideRead.model_validate(ov)


@router.delete("/overrides/{override_id}")
def delete_override(override_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    from app.models.routine import DailyScheduleBlock
    from app.services.scheduler_service import generate_day_schedule

    ov = db.get(ScheduleOverride, override_id)
    if ov is None:
        raise HTTPException(status_code=404, detail="Schedule override not found")
    ov_date = ov.override_date
    db.delete(ov)
    db.commit()

    has_blocks = db.scalars(
        select(DailyScheduleBlock).where(DailyScheduleBlock.schedule_date == ov_date)
    ).first()
    if has_blocks is not None:
        generate_day_schedule(db, ov_date, preserve_locked=True)
    return {"deleted": True}
