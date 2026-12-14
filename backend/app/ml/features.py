"""Deterministic Feature Engineering for River Online Models A, B, C, and D."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ml_logs import DailyHabitSummary, StudySession
from app.models.routine import AcademicEvent, MonthlyTask
from app.services.timetable_service import get_day_timetable


def hour_bucket_coarse(hour_of_day: int) -> str:
    h = int(hour_of_day) % 24
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "late_night"


def hour_bucket_fine(hour_of_day: int) -> str:
    """2-hour discrete bins enabling non-monotonic daily peaks in linear/logistic River models."""
    h = int(hour_of_day) % 24
    return f"hb_{h // 2:02d}"


def build_model_a_features(
    *,
    day_type: str,
    scheduled_class_hours: float,
    prior_day_class_hours: float,
    prior_day_study_hours: float,
    days_to_nearest_exam: int,
    avg_session_length_7d: float,
    early_exit_rate_7d: float,
    pending_monthly_task_hours: float,
    wake_up_time_decimal: float,
) -> dict[str, Any]:
    """
    Feature vector for Model A ("Beat the AI" Daily & Holiday Study Predictor).
    Categorical `day_type` is one-hot encoded; numeric features are standardized online.
    """
    return {
        "day_type": str(day_type).strip().lower(),
        "scheduled_class_hours": float(max(0.0, scheduled_class_hours)),
        "prior_day_class_hours": float(max(0.0, prior_day_class_hours)),
        "prior_day_study_hours": float(max(0.0, prior_day_study_hours)),
        "days_to_nearest_exam": float(max(0, min(60, days_to_nearest_exam))),
        "exam_urgency_inv": float(1.0 / (max(0, days_to_nearest_exam) + 2.0)),
        "avg_session_length_7d": float(max(10.0, min(180.0, avg_session_length_7d))),
        "early_exit_rate_7d": float(max(0.0, min(1.0, early_exit_rate_7d))),
        "pending_monthly_task_hours": float(max(0.0, min(80.0, pending_monthly_task_hours))),
        "wake_up_time_decimal": float(max(4.0, min(14.0, wake_up_time_decimal))),
    }


def build_model_b_features(
    subject_id: int | None,
    task_type: str,
    hour_of_day: int,
) -> dict[str, Any]:
    """
    Feature vector for Model B (Personal Time-Estimation Corrector).
    Uses OneHotEncoder for subject_key / task_type / coarse hour bucket + cyclical sin/cos hour encoding
    (never raw numeric subject_id_hash or linear hour_of_day).
    """
    h = int(hour_of_day) % 24
    angle = 2.0 * math.pi * h / 24.0
    return {
        "subject_key": f"sub_{subject_id}" if subject_id is not None else "sub_general",
        "task_type": (task_type or "revision").strip().lower(),
        "hour_bucket": hour_bucket_coarse(h),
        "hour_sin": math.sin(angle),
        "hour_cos": math.cos(angle),
    }


def build_model_c_features(
    hour_of_day: int,
    classes_attended_today: int,
    subject_difficulty: int,
    day_of_week: int,
) -> dict[str, Any]:
    """
    Feature vector for Model C (Peak Focus Window Binary Classifier).
    Uses discrete 2-hour bins + day-of-week one-hot + 1st & 2nd cyclical harmonics so the
    classifier can accurately learn non-monotonic daily peaks (e.g. morning + night peaks with afternoon dip).
    """
    h = int(hour_of_day) % 24
    dow = int(day_of_week) % 7
    h_rad1 = 2.0 * math.pi * h / 24.0
    h_rad2 = 4.0 * math.pi * h / 24.0
    d_rad = 2.0 * math.pi * dow / 7.0
    return {
        "hour_bin": hour_bucket_fine(h),
        "dow_bin": f"dow_{dow}",
        "hour_sin1": math.sin(h_rad1),
        "hour_cos1": math.cos(h_rad1),
        "hour_sin2": math.sin(h_rad2),
        "hour_cos2": math.cos(h_rad2),
        "dow_sin": math.sin(d_rad),
        "dow_cos": math.cos(d_rad),
        "classes_attended_today": float(max(0, min(10, classes_attended_today))),
        "subject_difficulty": float(max(1, min(5, subject_difficulty))),
    }


def extract_day_model_a_features(db: Session, target_date: date) -> tuple[dict[str, Any], str, float, bool]:
    """
    Build Model A features directly from SQLite tables for `target_date`.
    Returns `(features_dict, day_type_str, scheduled_class_hours, is_holiday)`.
    """
    day_tt = get_day_timetable(db, target_date)
    day_type = "holiday" if day_tt.is_holiday else day_tt.day_weight.lower()
    sched_hrs = float(day_tt.active_class_hours)

    # Prior day class & study hours
    yesterday = target_date - timedelta(days=1)
    prev_summary = db.scalars(
        select(DailyHabitSummary).where(DailyHabitSummary.summary_date == yesterday)
    ).first()
    if prev_summary is not None:
        prior_class_hrs = float(prev_summary.scheduled_class_hours)
        prior_study_hrs = float(prev_summary.total_study_hours)
    else:
        prev_tt = get_day_timetable(db, yesterday)
        prior_class_hrs = float(prev_tt.active_class_hours)
        prior_study_hrs = 2.2

    # Nearest upcoming exam
    next_exam = db.scalars(
        select(AcademicEvent)
        .where(
            AcademicEvent.event_type.in_(["exam", "practical", "viva"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.event_date >= target_date,
        )
        .order_by(AcademicEvent.event_date.asc())
    ).first()
    days_to_exam = (next_exam.event_date - target_date).days if next_exam else 30

    # Trailing 7-day study sessions stats
    win_start = datetime.combine(target_date - timedelta(days=7), datetime.min.time())
    win_end = datetime.combine(target_date, datetime.min.time())
    recent_sessions = db.scalars(
        select(StudySession).where(
            StudySession.started_at >= win_start,
            StudySession.started_at < win_end,
        )
    ).all()
    if recent_sessions:
        avg_len_7d = sum(s.actual_mins for s in recent_sessions) / len(recent_sessions)
        early_rate_7d = sum(1 for s in recent_sessions if not s.completed_without_early_exit) / len(
            recent_sessions
        )
    else:
        avg_len_7d = 45.0
        early_rate_7d = 0.22

    # Pending monthly task hours
    pending_tasks = db.scalars(
        select(MonthlyTask).where(MonthlyTask.status != "done")
    ).all()
    pending_hours = sum(max(0.0, t.estimated_hours - t.completed_hours) for t in pending_tasks)

    wake_t = day_tt.wake_up.recommended_wake_up_time
    wake_dec = wake_t.hour + wake_t.minute / 60.0

    feats = build_model_a_features(
        day_type=day_type,
        scheduled_class_hours=sched_hrs,
        prior_day_class_hours=prior_class_hrs,
        prior_day_study_hours=prior_study_hrs,
        days_to_nearest_exam=days_to_exam,
        avg_session_length_7d=avg_len_7d,
        early_exit_rate_7d=early_rate_7d,
        pending_monthly_task_hours=pending_hours,
        wake_up_time_decimal=wake_dec,
    )
    return feats, day_type, sched_hrs, day_tt.is_holiday
