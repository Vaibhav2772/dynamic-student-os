"""ML Engine, Passive Focus Timer Session Logging, Beat-the-AI, and Insights Routes."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml.engine import (
    build_ml_insights,
    get_beat_ai_today,
    get_ml_engine,
    rollover_day_and_learn_model_a,
)
from app.models.ml_logs import StudySession
from app.models.routine import MonthlyTask
from app.models.timetable import Subject
from app.schemas.ml import (
    BeatTheAITodayResponse,
    MLInsightsResponse,
    SessionLogResponse,
    StudySessionCreate,
    StudySessionRead,
)
from app.services.timetable_service import get_day_timetable

router = APIRouter(prefix="/api/ml", tags=["ml"])


def _to_local_naive(dt: datetime) -> datetime:
    """Normalize timezone-aware (e.g. browser UTC ISO `...Z`) datetimes to local naive wall-clock."""
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


@router.post("/sessions", response_model=SessionLogResponse, status_code=201)
def log_study_session(
    payload: StudySessionCreate,
    db: Session = Depends(get_db),
) -> SessionLogResponse:
    """
    Passive Focus Timer session endpoint:
    1. Persists `study_sessions` row.
    2. Performs thread-safe online `learn_one()` updates on Models B, C, and D + atomic joblib save.
    3. Credits `MonthlyTask.completed_hours` if linked.
    4. Updates today's Beat-the-AI progress and win status.
    """
    subject: Subject | None = None
    if payload.subject_id is not None:
        subject = db.get(Subject, payload.subject_id)
        if subject is None:
            raise HTTPException(status_code=404, detail="Subject not found")

    now_local = datetime.now()
    ended_at = _to_local_naive(payload.ended_at) if payload.ended_at is not None else now_local
    started_at = (
        _to_local_naive(payload.started_at)
        if payload.started_at is not None
        else (ended_at - timedelta(minutes=payload.actual_mins))
    )
    session_date = started_at.date()
    hour_of_day = payload.hour_of_day if payload.hour_of_day is not None else started_at.hour

    day_tt = get_day_timetable(db, session_date)
    day_type = "holiday" if day_tt.is_holiday else day_tt.day_weight.lower()
    classes_today = len([s for s in day_tt.slots if s.status != "cancelled"])
    difficulty = subject.difficulty if subject else 3

    record = StudySession(
        subject_id=payload.subject_id,
        task_id=payload.task_id,
        task_type=payload.task_type.strip().lower(),
        started_at=started_at,
        ended_at=ended_at,
        planned_mins=round(payload.planned_mins, 2),
        actual_mins=round(payload.actual_mins, 2),
        completed_without_early_exit=payload.completed_without_early_exit,
        hour_of_day=hour_of_day,
        day_type=day_type,
        is_synthetic=False,
    )
    db.add(record)

    # Credit linked MonthlyTask completed_hours automatically
    if payload.task_id is not None:
        task = db.get(MonthlyTask, payload.task_id)
        if task is not None:
            task.completed_hours = round(
                min(task.estimated_hours, task.completed_hours + payload.actual_mins / 60.0), 2
            )
            if task.completed_hours >= task.estimated_hours:
                task.status = "done"
            elif task.status == "todo":
                task.status = "in_progress"

    db.commit()
    db.refresh(record)

    # Incremental River online updates (Models B, C, D)
    engine = get_ml_engine()
    updated_ratio = engine.learn_time_ratio(
        subject_id=record.subject_id,
        task_type=record.task_type,
        hour_of_day=record.hour_of_day,
        planned_mins=record.planned_mins,
        actual_mins=record.actual_mins,
    )
    updated_focus = engine.learn_focus_session(
        hour_of_day=record.hour_of_day,
        classes_attended_today=classes_today,
        subject_difficulty=difficulty,
        day_of_week=session_date.weekday(),
        completed_without_early_exit=record.completed_without_early_exit,
    )
    updated_block = engine.learn_block_size(
        subject_id=record.subject_id,
        actual_mins=record.actual_mins,
        completed_without_early_exit=record.completed_without_early_exit,
    )

    beat_ai = get_beat_ai_today(db, session_date)

    return SessionLogResponse(
        session=StudySessionRead(
            id=record.id,
            subject_id=record.subject_id,
            subject_code=subject.code if subject else None,
            task_id=record.task_id,
            task_type=record.task_type,
            started_at=record.started_at,
            ended_at=record.ended_at,
            planned_mins=record.planned_mins,
            actual_mins=record.actual_mins,
            completed_without_early_exit=record.completed_without_early_exit,
            hour_of_day=record.hour_of_day,
            day_type=record.day_type,
            is_synthetic=record.is_synthetic,
        ),
        beat_ai_today=beat_ai,
        updated_time_ratio=updated_ratio,
        updated_focus_prob=updated_focus,
        updated_optimal_block_mins=updated_block,
    )


@router.get("/sessions", response_model=list[StudySessionRead])
def list_study_sessions(
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[StudySessionRead]:
    subs = {s.id: s.code for s in db.scalars(select(Subject)).all()}
    rows = db.scalars(
        select(StudySession).order_by(StudySession.started_at.desc()).limit(limit)
    ).all()
    return [
        StudySessionRead(
            id=r.id,
            subject_id=r.subject_id,
            subject_code=subs.get(r.subject_id) if r.subject_id else None,
            task_id=r.task_id,
            task_type=r.task_type,
            started_at=r.started_at,
            ended_at=r.ended_at,
            planned_mins=r.planned_mins,
            actual_mins=r.actual_mins,
            completed_without_early_exit=r.completed_without_early_exit,
            hour_of_day=r.hour_of_day,
            day_type=r.day_type,
            is_synthetic=r.is_synthetic,
        )
        for r in rows
    ]


@router.post("/seed-synthetic")
def seed_synthetic_ml_baseline(
    num_days: int = Query(default=120, ge=30, le=365),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_ml_engine().reset_and_reseed(db=db, num_days=num_days, seed=42)


@router.post("/rollover-day")
def trigger_daily_model_a_learn(
    summary_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return rollover_day_and_learn_model_a(db, summary_date=summary_date)


@router.get("/beat-ai/today", response_model=BeatTheAITodayResponse)
def read_beat_ai_today(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> BeatTheAITodayResponse:
    return get_beat_ai_today(db, target_date=target_date)


@router.get("/insights", response_model=MLInsightsResponse)
def read_ml_insights(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> MLInsightsResponse:
    return build_ml_insights(db, target_date=target_date)
