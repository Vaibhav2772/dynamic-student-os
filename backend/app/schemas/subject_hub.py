"""Pydantic v2 schemas for Subject Hub, Local Vault, Attendance Safe-Skip, and SGPA."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.timetable import SubjectSummaryRead


class SyllabusTopicCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    exam_weight: Literal["high_pyq", "medium", "low"] = "medium"
    estimated_mins: int = Field(default=45, ge=5, le=600)
    is_completed: bool = False
    order_index: int | None = None


class SyllabusTopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    exam_weight: Literal["high_pyq", "medium", "low"] | None = None
    estimated_mins: int | None = Field(default=None, ge=5, le=600)
    is_completed: bool | None = None
    order_index: int | None = None


class SyllabusTopicRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    unit_id: int
    title: str
    is_completed: bool
    exam_weight: str
    estimated_mins: int
    order_index: int


class SyllabusUnitCreate(BaseModel):
    unit_number: int = Field(..., ge=1, le=30)
    title: str = Field(..., min_length=1, max_length=255)
    order_index: int | None = None


class SyllabusUnitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    unit_number: int
    slug: str
    title: str
    order_index: int
    completion_pct: float = 0.0
    topics: list[SyllabusTopicRead] = Field(default_factory=list)


class LectureLinkCreate(BaseModel):
    unit_id: int | None = None
    topic_id: int | None = None
    title: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=4, max_length=1024)
    platform: str = Field(default="youtube", max_length=64)
    notes: str | None = None


class LectureLinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    unit_id: int | None
    topic_id: int | None
    title: str
    url: str
    platform: str
    notes: str | None


class StudyMaterialRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    subject_code: str = ""
    subject_name: str = ""
    unit_id: int
    unit_title: str = ""
    filename: str
    relative_local_path: str
    file_type: str
    file_size_bytes: int
    tags: list[str]
    uploaded_at: datetime


class SubjectAttendanceStats(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    threshold_pct: float
    attended: int
    missed: int
    cancelled: int
    conducted: int
    attendance_pct: float
    is_above_threshold: bool
    safe_skips: int
    recovery_classes_needed: int | None
    can_recover: bool
    status_badge: Literal["safe", "warning", "critical"]


class AttendanceLogUpsert(BaseModel):
    subject_id: int
    class_date: date
    slot_id: int | None = None
    status: Literal["attended", "missed", "cancelled"]


class AttendanceLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    class_date: date
    slot_id: int | None
    status: str


class TodayAttendanceCheckinItem(BaseModel):
    slot_id: int | None
    subject_id: int
    subject_code: str
    subject_name: str
    start_time: time | None
    end_time: time | None
    slot_type: str
    room: str | None
    logged_status: Literal["attended", "missed", "cancelled"] | None
    current_attendance_pct: float
    safe_skips: int
    recovery_classes_needed: int | None


class SubjectGradeRequirement(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    credits: float
    internal_marks: float
    internal_max_marks: float
    end_sem_max_marks: float
    target_grade: str
    target_grade_points: float
    target_total_cutoff: float
    required_end_sem_marks: float
    required_end_sem_pct: float
    is_achievable: bool
    projected_grade_at_current_pace: str
    projected_grade_points_at_current_pace: float


class SGPASubjectOverrideInput(BaseModel):
    subject_id: int
    internal_marks: float | None = None
    target_grade: str | None = None


class SGPACalculationRequest(BaseModel):
    overrides: list[SGPASubjectOverrideInput] = Field(default_factory=list)


class SGPACalculationResponse(BaseModel):
    total_enrolled_credits: float
    target_sgpa: float
    projected_sgpa_at_current_pace: float
    grade_scale: dict[str, dict[str, float]]
    subjects: list[SubjectGradeRequirement]


class SubjectDetailRead(BaseModel):
    summary: SubjectSummaryRead
    units: list[SyllabusUnitRead]
    lecture_links: list[LectureLinkRead]
    study_materials: list[StudyMaterialRead]
    attendance: SubjectAttendanceStats
    grade_requirement: SubjectGradeRequirement
