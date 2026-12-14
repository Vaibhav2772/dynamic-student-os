"""Academic Calendar, Assignment Urgency Tracker, and Exam Crunch Mode Routes."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.integrations.google_calendar import upsert_academic_event_to_gcal
from app.integrations.n8n_client import dispatch_n8n_webhook
from app.models.routine import AcademicEvent, DailyScheduleBlock
from app.models.timetable import Subject
from app.schemas.routine import (
    AcademicEventCreate,
    AcademicEventRead,
    AcademicEventUpdate,
    AssignmentTrackerItem,
    CrunchModeToggleRequest,
    CrunchModeToggleResponse,
    ExamCrunchAlert,
)
from app.services.calendar_crunch_service import (
    get_assignment_tracker,
    get_exam_crunch_alerts,
    list_academic_events,
    serialize_academic_event,
    toggle_subject_crunch_mode,
)
from app.services.scheduler_service import generate_day_schedule

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


def _recompute_holiday_window(db: Session, start_d: date, end_d: date | None) -> None:
    final_d = end_d or start_d
    span = min(14, max(0, (final_d - start_d).days) + 1)
    for offset in range(span):
        d = start_d + timedelta(days=offset)
        existing = db.scalars(
            select(DailyScheduleBlock).where(DailyScheduleBlock.schedule_date == d)
        ).first()
        if existing is not None:
            generate_day_schedule(db, d, preserve_locked=True)


@router.get("/events", response_model=list[AcademicEventRead])
def get_events(
    event_type: str | None = Query(default=None),
    include_completed: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[AcademicEventRead]:
    return list_academic_events(
        db, event_type=event_type, include_completed=include_completed
    )


@router.post("/events", response_model=AcademicEventRead, status_code=201)
def create_event(
    payload: AcademicEventCreate,
    db: Session = Depends(get_db),
) -> AcademicEventRead:
    if payload.subject_id is not None and db.get(Subject, payload.subject_id) is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    ev = AcademicEvent(**payload.model_dump())
    db.add(ev)
    db.commit()
    db.refresh(ev)

    if ev.event_type == "holiday":
        _recompute_holiday_window(db, ev.event_date, ev.end_date)

    # Best-effort Google Calendar sync & n8n outbound webhook (graceful no-op when unconfigured)
    upsert_academic_event_to_gcal(db, ev)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    sub = subs.get(ev.subject_id) if ev.subject_id else None
    dispatch_n8n_webhook(
        channel="exam_reminders",
        event_name="academic_event.created",
        payload={
            "event_id": ev.id,
            "title": ev.title,
            "event_type": ev.event_type,
            "subject_code": sub.code if sub else None,
            "event_date": ev.event_date.isoformat(),
            "days_remaining": (ev.event_date - date.today()).days,
        },
    )

    db.refresh(ev)
    return serialize_academic_event(ev, subs)


@router.patch("/events/{event_id}", response_model=AcademicEventRead)
def update_event(
    event_id: int,
    payload: AcademicEventUpdate,
    db: Session = Depends(get_db),
) -> AcademicEventRead:
    ev = db.get(AcademicEvent, event_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Academic event not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ev, k, v)
    db.commit()
    db.refresh(ev)

    if ev.event_type == "holiday":
        _recompute_holiday_window(db, ev.event_date, ev.end_date)

    upsert_academic_event_to_gcal(db, ev)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    sub = subs.get(ev.subject_id) if ev.subject_id else None
    dispatch_n8n_webhook(
        channel="exam_reminders",
        event_name="academic_event.updated",
        payload={
            "event_id": ev.id,
            "title": ev.title,
            "event_type": ev.event_type,
            "subject_code": sub.code if sub else None,
            "event_date": ev.event_date.isoformat(),
            "is_completed": ev.is_completed,
        },
    )
    return serialize_academic_event(ev, subs)


@router.delete("/events/{event_id}")
def delete_event(event_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    ev = db.get(AcademicEvent, event_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Academic event not found")
    was_holiday = ev.event_type == "holiday"
    s_date, e_date = ev.event_date, ev.end_date
    db.delete(ev)
    db.commit()
    if was_holiday:
        _recompute_holiday_window(db, s_date, e_date)
    return {"deleted": True}


@router.get("/assignments", response_model=list[AssignmentTrackerItem])
def read_assignment_tracker(
    ref_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[AssignmentTrackerItem]:
    return get_assignment_tracker(db, ref_date=ref_date)


@router.get("/crunch-alerts", response_model=list[ExamCrunchAlert])
def read_exam_crunch_alerts(
    ref_date: date | None = Query(default=None),
    window_days: int = Query(default=14, ge=1, le=60),
    db: Session = Depends(get_db),
) -> list[ExamCrunchAlert]:
    return get_exam_crunch_alerts(db, ref_date=ref_date, window_days=window_days)


@router.post("/crunch-mode/{subject_id}", response_model=CrunchModeToggleResponse)
def activate_or_toggle_crunch_mode(
    subject_id: int,
    payload: CrunchModeToggleRequest,
    ref_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> CrunchModeToggleResponse:
    return toggle_subject_crunch_mode(
        db,
        subject_id=subject_id,
        active=payload.active,
        auto_rebalance_days=payload.auto_rebalance_days,
        ref_date=ref_date,
    )
