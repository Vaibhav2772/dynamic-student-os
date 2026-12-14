"""Attendance Summary, Daily Check-In Widget, and Safe-Skip Log Routes."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.timetable import Subject
from app.schemas.subject_hub import (
    AttendanceLogRead,
    AttendanceLogUpsert,
    SubjectAttendanceStats,
    TodayAttendanceCheckinItem,
)
from app.services.attendance_sgpa_service import (
    get_subject_attendance_stats,
    get_today_attendance_checkin,
    upsert_attendance_log,
)
from app.services.timetable_service import get_or_create_profile

router = APIRouter(prefix="/api/attendance", tags=["attendance"])


@router.get("/summary", response_model=list[SubjectAttendanceStats])
def get_attendance_summary(
    enrolled_only: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[SubjectAttendanceStats]:
    stmt = select(Subject).order_by(Subject.code.asc())
    if enrolled_only:
        stmt = stmt.where(Subject.is_enrolled.is_(True))
    subjects = db.scalars(stmt).all()
    threshold = get_or_create_profile(db).attendance_threshold
    return [get_subject_attendance_stats(db, sub, threshold) for sub in subjects]


@router.get("/today", response_model=list[TodayAttendanceCheckinItem])
def get_today_checkin(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TodayAttendanceCheckinItem]:
    return get_today_attendance_checkin(db, target_date or date.today())


@router.post("/log")
def log_attendance(
    payload: AttendanceLogUpsert, db: Session = Depends(get_db)
) -> dict[str, Any]:
    subject = db.get(Subject, payload.subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    record = upsert_attendance_log(db, payload)
    updated_stats = get_subject_attendance_stats(db, subject)
    return {
        "log": AttendanceLogRead.model_validate(record),
        "stats": updated_stats,
    }
