"""Deterministic Attendance Safe-Skip (Decimal precision) & SGPA / End-Sem Marks Calculator."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.subject_hub import AttendanceLog
from app.models.timetable import Subject
from app.schemas.subject_hub import (
    AttendanceLogUpsert,
    SGPACalculationResponse,
    SGPASubjectOverrideInput,
    SubjectAttendanceStats,
    SubjectGradeRequirement,
    TodayAttendanceCheckinItem,
)
from app.services.timetable_service import get_day_timetable, get_or_create_profile

# Standard 10-point Indian university grading scale (percentage cutoffs & grade points)
GRADE_SCALE: dict[str, dict[str, float]] = {
    "O": {"cutoff_pct": 90.0, "points": 10.0},
    "A+": {"cutoff_pct": 85.0, "points": 9.5},  # Supported alias; primary 10-pt steps below
    "A": {"cutoff_pct": 80.0, "points": 9.0},
    "B+": {"cutoff_pct": 70.0, "points": 8.0},
    "B": {"cutoff_pct": 60.0, "points": 7.0},
    "C": {"cutoff_pct": 50.0, "points": 6.0},
    "P": {"cutoff_pct": 40.0, "points": 5.0},
    "F": {"cutoff_pct": 0.0, "points": 0.0},
}

ORDERED_STANDARD_GRADES: list[tuple[str, float, float]] = [
    ("O", 90.0, 10.0),
    ("A", 80.0, 9.0),
    ("B+", 70.0, 8.0),
    ("B", 60.0, 7.0),
    ("C", 50.0, 6.0),
    ("P", 40.0, 5.0),
    ("F", 0.0, 0.0),
]


def compute_attendance_math(
    attended: int,
    missed: int,
    cancelled: int,
    threshold_pct: float,
    subject_id: int = 0,
    subject_code: str = "",
    subject_name: str = "",
) -> SubjectAttendanceStats:
    """
    Exact Decimal attendance calculator avoiding IEEE-754 floor/ceil off-by-one errors
    and guarding against threshold_pct >= 100 division by zero.
    """
    a_dec = Decimal(max(0, int(attended)))
    m_dec = Decimal(max(0, int(missed)))
    c_int = max(0, int(cancelled))
    n_dec = a_dec + m_dec

    thresh_dec = Decimal(str(threshold_pct))
    if thresh_dec <= Decimal("0"):
        thresh_dec = Decimal("75")
    if thresh_dec > Decimal("100"):
        thresh_dec = Decimal("100")

    t_ratio = thresh_dec / Decimal("100")
    threshold_float = float(thresh_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    if n_dec == Decimal("0"):
        return SubjectAttendanceStats(
            subject_id=subject_id,
            subject_code=subject_code,
            subject_name=subject_name,
            threshold_pct=threshold_float,
            attended=int(a_dec),
            missed=int(m_dec),
            cancelled=c_int,
            conducted=0,
            attendance_pct=100.0,
            is_above_threshold=True,
            safe_skips=0,
            recovery_classes_needed=0,
            can_recover=True,
            status_badge="safe",
        )

    pct_dec = (a_dec * Decimal("100")) / n_dec
    pct_float = float(pct_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    # Guard against attendance_threshold >= 100 (where 1 - T == 0)
    if t_ratio >= Decimal("1"):
        if a_dec == n_dec:
            return SubjectAttendanceStats(
                subject_id=subject_id,
                subject_code=subject_code,
                subject_name=subject_name,
                threshold_pct=threshold_float,
                attended=int(a_dec),
                missed=int(m_dec),
                cancelled=c_int,
                conducted=int(n_dec),
                attendance_pct=100.0,
                is_above_threshold=True,
                safe_skips=0,
                recovery_classes_needed=0,
                can_recover=True,
                status_badge="warning",
            )
        return SubjectAttendanceStats(
            subject_id=subject_id,
            subject_code=subject_code,
            subject_name=subject_name,
            threshold_pct=threshold_float,
            attended=int(a_dec),
            missed=int(m_dec),
            cancelled=c_int,
            conducted=int(n_dec),
            attendance_pct=pct_float,
            is_above_threshold=False,
            safe_skips=0,
            recovery_classes_needed=None,
            can_recover=False,
            status_badge="critical",
        )

    required_attended = t_ratio * n_dec
    if a_dec >= required_attended:
        raw_skips = (a_dec - required_attended) / t_ratio
        safe_skips = int(raw_skips.to_integral_value(rounding=ROUND_FLOOR))
        badge: Literal["safe", "warning", "critical"] = "safe" if safe_skips >= 2 else "warning"
        return SubjectAttendanceStats(
            subject_id=subject_id,
            subject_code=subject_code,
            subject_name=subject_name,
            threshold_pct=threshold_float,
            attended=int(a_dec),
            missed=int(m_dec),
            cancelled=c_int,
            conducted=int(n_dec),
            attendance_pct=pct_float,
            is_above_threshold=True,
            safe_skips=safe_skips,
            recovery_classes_needed=0,
            can_recover=True,
            status_badge=badge,
        )

    raw_recovery = (required_attended - a_dec) / (Decimal("1") - t_ratio)
    recovery_needed = int(raw_recovery.to_integral_value(rounding=ROUND_CEILING))
    return SubjectAttendanceStats(
        subject_id=subject_id,
        subject_code=subject_code,
        subject_name=subject_name,
        threshold_pct=threshold_float,
        attended=int(a_dec),
        missed=int(m_dec),
        cancelled=c_int,
        conducted=int(n_dec),
        attendance_pct=pct_float,
        is_above_threshold=False,
        safe_skips=0,
        recovery_classes_needed=recovery_needed,
        can_recover=True,
        status_badge="critical",
    )


def get_subject_attendance_stats(
    db: Session, subject: Subject, threshold_pct: float | None = None
) -> SubjectAttendanceStats:
    if threshold_pct is None:
        threshold_pct = get_or_create_profile(db).attendance_threshold

    logs = db.scalars(
        select(AttendanceLog).where(AttendanceLog.subject_id == subject.id)
    ).all()
    attended = sum(1 for l in logs if l.status == "attended")
    missed = sum(1 for l in logs if l.status == "missed")
    cancelled = sum(1 for l in logs if l.status == "cancelled")

    return compute_attendance_math(
        attended=attended,
        missed=missed,
        cancelled=cancelled,
        threshold_pct=threshold_pct,
        subject_id=subject.id,
        subject_code=subject.code,
        subject_name=subject.name,
    )


def upsert_attendance_log(db: Session, payload: AttendanceLogUpsert) -> AttendanceLog:
    """
    Idempotently create or update an attendance record.
    Explicitly handles `slot_id IS NULL` so SQLite NULL uniqueness rules never allow duplicates.
    """
    stmt = select(AttendanceLog).where(
        AttendanceLog.subject_id == payload.subject_id,
        AttendanceLog.class_date == payload.class_date,
    )
    if payload.slot_id is None:
        stmt = stmt.where(AttendanceLog.slot_id.is_(None))
    else:
        stmt = stmt.where(AttendanceLog.slot_id == payload.slot_id)

    existing = db.scalars(stmt).first()
    if existing is not None:
        existing.status = payload.status
        db.commit()
        db.refresh(existing)
        return existing

    record = AttendanceLog(
        subject_id=payload.subject_id,
        class_date=payload.class_date,
        slot_id=payload.slot_id,
        status=payload.status,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_today_attendance_checkin(
    db: Session, target_date: date
) -> list[TodayAttendanceCheckinItem]:
    day_tt = get_day_timetable(db, target_date)
    profile = get_or_create_profile(db)

    items: list[TodayAttendanceCheckinItem] = []
    stats_cache: dict[int, SubjectAttendanceStats] = {}
    for slot in day_tt.slots:
        if slot.subject_id not in stats_cache:
            sub = db.get(Subject, slot.subject_id)
            if sub is None:
                continue
            stats_cache[slot.subject_id] = get_subject_attendance_stats(
                db, sub, profile.attendance_threshold
            )
        st = stats_cache[slot.subject_id]
        items.append(
            TodayAttendanceCheckinItem(
                slot_id=slot.slot_id,
                subject_id=slot.subject_id,
                subject_code=slot.subject_code,
                subject_name=slot.subject_name,
                start_time=slot.start_time,
                end_time=slot.end_time,
                slot_type=slot.slot_type,
                room=slot.room,
                logged_status=slot.attendance_status,
                current_attendance_pct=st.attendance_pct,
                safe_skips=st.safe_skips,
                recovery_classes_needed=st.recovery_classes_needed,
            )
        )
    return items


def _grade_from_percentage(pct: float) -> tuple[str, float]:
    for grade, cutoff, pts in ORDERED_STANDARD_GRADES:
        if pct >= cutoff:
            return grade, pts
    return "F", 0.0


def compute_subject_grade_requirement(
    subject: Subject,
    internal_override: float | None = None,
    target_grade_override: str | None = None,
) -> SubjectGradeRequirement:
    internal = (
        max(0.0, min(subject.internal_max_marks, internal_override))
        if internal_override is not None
        else max(0.0, min(subject.internal_max_marks, subject.internal_marks))
    )
    target_grade = (target_grade_override or subject.target_grade or "A").strip().upper()
    if target_grade not in GRADE_SCALE:
        target_grade = "A"

    grade_info = GRADE_SCALE[target_grade]
    total_max = subject.internal_max_marks + subject.end_sem_max_marks
    target_total_cutoff = round((grade_info["cutoff_pct"] / 100.0) * total_max, 2)
    required_end_sem = round(max(0.0, target_total_cutoff - internal), 2)
    is_achievable = required_end_sem <= subject.end_sem_max_marks
    req_pct = (
        round((required_end_sem / subject.end_sem_max_marks) * 100.0, 2)
        if subject.end_sem_max_marks > 0
        else 0.0
    )

    # Current pace: extrapolate internal % across total marks
    internal_ratio = (
        (internal / subject.internal_max_marks) if subject.internal_max_marks > 0 else 0.0
    )
    projected_total_pct = round(internal_ratio * 100.0, 2)
    proj_grade, proj_pts = _grade_from_percentage(projected_total_pct)

    return SubjectGradeRequirement(
        subject_id=subject.id,
        subject_code=subject.code,
        subject_name=subject.name,
        credits=subject.credits,
        internal_marks=round(internal, 2),
        internal_max_marks=subject.internal_max_marks,
        end_sem_max_marks=subject.end_sem_max_marks,
        target_grade=target_grade,
        target_grade_points=grade_info["points"],
        target_total_cutoff=target_total_cutoff,
        required_end_sem_marks=required_end_sem,
        required_end_sem_pct=req_pct,
        is_achievable=is_achievable,
        projected_grade_at_current_pace=proj_grade,
        projected_grade_points_at_current_pace=proj_pts,
    )


def calculate_semester_sgpa(
    db: Session, overrides: list[SGPASubjectOverrideInput] | None = None
) -> SGPACalculationResponse:
    override_map = {item.subject_id: item for item in (overrides or [])}
    enrolled_subjects = db.scalars(
        select(Subject).where(Subject.is_enrolled.is_(True)).order_by(Subject.code.asc())
    ).all()

    reqs: list[SubjectGradeRequirement] = []
    total_credits = Decimal("0")
    target_weighted = Decimal("0")
    proj_weighted = Decimal("0")

    for sub in enrolled_subjects:
        ov = override_map.get(sub.id)
        req = compute_subject_grade_requirement(
            sub,
            internal_override=ov.internal_marks if ov else None,
            target_grade_override=ov.target_grade if ov else None,
        )
        reqs.append(req)
        cred_dec = Decimal(str(sub.credits))
        total_credits += cred_dec
        target_weighted += cred_dec * Decimal(str(req.target_grade_points))
        proj_weighted += cred_dec * Decimal(str(req.projected_grade_points_at_current_pace))

    if total_credits > Decimal("0"):
        target_sgpa = float(
            (target_weighted / total_credits).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        projected_sgpa = float(
            (proj_weighted / total_credits).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
    else:
        target_sgpa = 0.0
        projected_sgpa = 0.0

    return SGPACalculationResponse(
        total_enrolled_credits=float(total_credits),
        target_sgpa=target_sgpa,
        projected_sgpa_at_current_pace=projected_sgpa,
        grade_scale=GRADE_SCALE,
        subjects=reqs,
    )
