"""Deterministic Academic Calendar, Assignment Urgency Tracker, and 14-Day Exam Crunch Engine."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.routine import AcademicEvent, MonthlyTask
from app.models.subject_hub import SyllabusUnit
from app.models.timetable import Subject
from app.schemas.routine import (
    AcademicEventRead,
    AssignmentTrackerItem,
    CrunchModeToggleResponse,
    ExamCrunchAlert,
)
from app.services.scheduler_service import clear_future_planned_blocks_and_rebalance
from app.services.subject_vault_service import compute_syllabus_completion

# Optional Phase 4 ML Model D slippage probability hook: (remaining_hours, days_until_exam, subject_id) -> float [0..1]
SlippageProbFn = Callable[[float, int, int], float]


def serialize_academic_event(
    ev: AcademicEvent, sub_map: dict[int, Subject]
) -> AcademicEventRead:
    sub = sub_map.get(ev.subject_id) if ev.subject_id else None
    return AcademicEventRead(
        id=ev.id,
        title=ev.title,
        event_type=ev.event_type,
        subject_id=ev.subject_id,
        subject_code=sub.code if sub else None,
        subject_name=sub.name if sub else None,
        event_date=ev.event_date,
        end_date=ev.end_date,
        start_time=ev.start_time,
        end_time=ev.end_time,
        is_completed=ev.is_completed,
        google_calendar_event_id=ev.google_calendar_event_id,
        reminder_state=ev.reminder_state or {},
        description=ev.description,
    )


def list_academic_events(
    db: Session,
    event_type: str | None = None,
    include_completed: bool = True,
) -> list[AcademicEventRead]:
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    stmt = select(AcademicEvent).order_by(
        AcademicEvent.event_date.asc(), AcademicEvent.id.asc()
    )
    if event_type:
        stmt = stmt.where(AcademicEvent.event_type == event_type)
    if not include_completed:
        stmt = stmt.where(AcademicEvent.is_completed.is_(False))
    rows = db.scalars(stmt).all()
    return [serialize_academic_event(r, subs) for r in rows]


def _classify_urgency(
    days_remaining: int, is_completed: bool
) -> Literal["overdue", "critical_48h", "soon_7d", "upcoming", "completed"]:
    if is_completed:
        return "completed"
    if days_remaining < 0:
        return "overdue"
    if days_remaining <= 2:
        return "critical_48h"
    if days_remaining <= 7:
        return "soon_7d"
    return "upcoming"


def get_assignment_tracker(
    db: Session, ref_date: date | None = None
) -> list[AssignmentTrackerItem]:
    """
    Unified Assignment & Lab Submission Tracker sorted strictly by urgency
    (uncompleted overdue/critical items first by due_date, then completed items).
    """
    today = ref_date or date.today()
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}

    ev_rows = db.scalars(
        select(AcademicEvent).where(
            AcademicEvent.event_type.in_(["assignment", "practical"])
        )
    ).all()
    task_rows = db.scalars(
        select(MonthlyTask).where(
            MonthlyTask.task_type.in_(["assignment", "lab", "project"])
        )
    ).all()

    items: list[AssignmentTrackerItem] = []

    for ev in ev_rows:
        sub = subs.get(ev.subject_id) if ev.subject_id else None
        d_rem = (ev.event_date - today).days
        items.append(
            AssignmentTrackerItem(
                source="academic_event",
                id=ev.id,
                title=ev.title,
                item_type=ev.event_type,
                subject_id=ev.subject_id,
                subject_code=sub.code if sub else None,
                subject_name=sub.name if sub else None,
                due_date=ev.event_date,
                days_remaining=d_rem,
                urgency_level=_classify_urgency(d_rem, ev.is_completed),
                is_completed=ev.is_completed,
                estimated_hours=None,
            )
        )

    for tk in task_rows:
        sub = subs.get(tk.subject_id) if tk.subject_id else None
        done = tk.status == "done"
        d_rem = (tk.deadline - today).days
        items.append(
            AssignmentTrackerItem(
                source="monthly_task",
                id=tk.id,
                title=tk.title,
                item_type=tk.task_type,
                subject_id=tk.subject_id,
                subject_code=sub.code if sub else None,
                subject_name=sub.name if sub else None,
                due_date=tk.deadline,
                days_remaining=d_rem,
                urgency_level=_classify_urgency(d_rem, done),
                is_completed=done,
                estimated_hours=round(max(0.0, tk.estimated_hours - tk.completed_hours), 2),
            )
        )

    items.sort(key=lambda x: (x.is_completed, x.days_remaining, x.title))
    return items


def _estimate_slippage_probability(remaining_hours: float, days_until_exam: int) -> float:
    """
    Deterministic logistic slippage risk estimator in [0.02, 0.99]
    comparing required daily hours for this exam against realistic ~1.5 hr/day per-subject budget.
    """
    if remaining_hours <= 0.1:
        return 0.03
    safe_days = max(0.5, float(days_until_exam))
    capacity_hours = safe_days * 1.4
    deficit_hours = remaining_hours - capacity_hours
    # Logistic calibration centered at deficit = 0
    prob = 1.0 / (1.0 + math.exp(-0.55 * deficit_hours))
    return max(0.02, min(0.99, prob))


def get_exam_crunch_alerts(
    db: Session,
    ref_date: date | None = None,
    window_days: int = 14,
    slippage_prob_fn: SlippageProbFn | None = None,
) -> list[ExamCrunchAlert]:
    """
    Inspect all upcoming exams/vivas/practicals within `window_days` (default 14 days),
    compute syllabus completion % & slippage risk, and emit readiness warnings.
    """
    today = ref_date or date.today()
    horizon = today + timedelta(days=window_days)

    exams = db.scalars(
        select(AcademicEvent)
        .where(
            AcademicEvent.event_type.in_(["exam", "viva", "practical"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.subject_id.is_not(None),
            AcademicEvent.event_date >= today,
            AcademicEvent.event_date <= horizon,
        )
        .order_by(AcademicEvent.event_date.asc())
    ).all()

    alerts: list[ExamCrunchAlert] = []
    for ev in exams:
        assert ev.subject_id is not None
        subject = db.scalars(
            select(Subject)
            .options(joinedload(Subject.units).joinedload(SyllabusUnit.topics))
            .where(Subject.id == ev.subject_id)
        ).unique().first()
        if subject is None:
            continue

        total_t, done_t, comp_pct, weighted_pct = compute_syllabus_completion(subject.units)
        rem_topics = max(0, total_t - done_t)
        rem_high_pyq = sum(
            1
            for u in subject.units
            for t in u.topics
            if not t.is_completed and t.exam_weight == "high_pyq"
        )
        rem_mins = sum(
            t.estimated_mins
            for u in subject.units
            for t in u.topics
            if not t.is_completed
        )
        rem_hours = round(rem_mins / 60.0, 2)
        days_until = max(0, (ev.event_date - today).days)

        if slippage_prob_fn is not None:
            raw_prob = slippage_prob_fn(rem_hours, days_until, subject.id)
        else:
            from app.ml.engine import get_ml_engine

            raw_prob, _corr_hrs, _cap_hrs = get_ml_engine().predict_syllabus_slippage_risk(
                remaining_raw_hours=rem_hours,
                days_until_exam=days_until,
                subject_id=subject.id,
            )
        slippage_pct = round(raw_prob * 100.0, 1)

        if slippage_pct >= 75.0 or (days_until <= 7 and comp_pct < 40.0):
            risk_level: Literal["low", "moderate", "high", "critical"] = "critical"
        elif slippage_pct >= 50.0 or comp_pct < 60.0:
            risk_level = "high"
        elif slippage_pct >= 25.0:
            risk_level = "moderate"
        else:
            risk_level = "low"

        day_str = "today" if days_until == 0 else (
            "in 1 day" if days_until == 1 else f"in {days_until} days"
        )
        headline = (
            f"{subject.name} {ev.event_type} {day_str} — "
            f"{comp_pct}% complete ({rem_high_pyq} High-PYQ topics remaining)"
        )

        alerts.append(
            ExamCrunchAlert(
                event_id=ev.id,
                exam_title=ev.title,
                event_type=ev.event_type,
                exam_date=ev.event_date,
                days_until_exam=days_until,
                subject_id=subject.id,
                subject_code=subject.code,
                subject_name=subject.name,
                completion_pct=comp_pct,
                weighted_completion_pct=weighted_pct,
                remaining_topics=rem_topics,
                remaining_high_pyq_topics=rem_high_pyq,
                remaining_estimated_hours=rem_hours,
                slippage_risk_pct=slippage_pct,
                risk_level=risk_level,
                crunch_mode_active=subject.crunch_mode_active,
                headline=headline,
            )
        )

    return alerts


def toggle_subject_crunch_mode(
    db: Session,
    subject_id: int,
    active: bool = True,
    auto_rebalance_days: int = 7,
    ref_date: date | None = None,
) -> CrunchModeToggleResponse:
    """
    1-Click Exam Crunch Mode activator:
    - Marks `subject.crunch_mode_active = active`.
    - Idempotently synthesizes high-priority PYQ revision tasks for units with uncompleted High-PYQ topics.
    - Rebalances the upcoming schedule so high-weight PYQ blocks supersede non-urgent monthly tasks.
    """
    today = ref_date or date.today()
    subject = db.scalars(
        select(Subject)
        .options(joinedload(Subject.units).joinedload(SyllabusUnit.topics))
        .where(Subject.id == subject_id)
    ).unique().first()
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    subject.crunch_mode_active = active
    synthesized_count = 0

    if active:
        nearest_exam = db.scalars(
            select(AcademicEvent)
            .where(
                AcademicEvent.subject_id == subject.id,
                AcademicEvent.event_type.in_(["exam", "viva", "practical"]),
                AcademicEvent.is_completed.is_(False),
                AcademicEvent.event_date >= today,
            )
            .order_by(AcademicEvent.event_date.asc())
        ).first()
        crunch_deadline = (
            max(today, nearest_exam.event_date - timedelta(days=1))
            if nearest_exam
            else today + timedelta(days=7)
        )

        existing_crunch_unit_ids = set(
            db.scalars(
                select(MonthlyTask.unit_id).where(
                    MonthlyTask.subject_id == subject.id,
                    MonthlyTask.task_type == "pyq_practice",
                    MonthlyTask.status != "done",
                    MonthlyTask.unit_id.is_not(None),
                )
            ).all()
        )

        for unit in subject.units:
            if unit.id in existing_crunch_unit_ids:
                continue
            high_pyq_pending = [
                t for t in unit.topics if not t.is_completed and t.exam_weight == "high_pyq"
            ]
            fallback_pending = [t for t in unit.topics if not t.is_completed]
            target_topics = high_pyq_pending or fallback_pending
            if not target_topics:
                continue

            est_hrs = round(
                max(0.75, sum(t.estimated_mins for t in target_topics) / 60.0), 2
            )
            db.add(
                MonthlyTask(
                    title=f"PYQ Sprint — {subject.code} Unit {unit.unit_number}: {unit.title}",
                    subject_id=subject.id,
                    unit_id=unit.id,
                    estimated_hours=est_hrs,
                    deadline=crunch_deadline,
                    cognitive_load="heavy",
                    task_type="pyq_practice",
                    status="todo",
                    completed_hours=0.0,
                )
            )
            synthesized_count += 1

    db.commit()

    rebalanced = clear_future_planned_blocks_and_rebalance(db, start_date=today)
    action_word = "activated" if active else "deactivated"
    return CrunchModeToggleResponse(
        subject_id=subject.id,
        subject_code=subject.code,
        crunch_mode_active=subject.crunch_mode_active,
        synthesized_pyq_tasks=synthesized_count,
        rebalanced_days=min(auto_rebalance_days, len(rebalanced)),
        message=(
            f"Exam Crunch Mode {action_word} for {subject.code}; "
            f"created {synthesized_count} PYQ sprint tasks and rebalanced {len(rebalanced)} days."
        ),
    )
