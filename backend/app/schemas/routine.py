"""Pydantic v2 schemas for Monthly Tasks, Adaptive Routine Blocks, Calendar, Crunch Mode, and Integrations."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MonthlyTaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    subject_id: int | None = None
    unit_id: int | None = None
    estimated_hours: float = Field(default=2.0, gt=0.0, le=200.0)
    deadline: date
    cognitive_load: Literal["heavy", "medium", "light"] = "medium"
    task_type: Literal[
        "assignment", "lab", "revision", "pyq_practice", "micro", "project"
    ] = "revision"


class MonthlyTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    subject_id: int | None = None
    unit_id: int | None = None
    estimated_hours: float | None = Field(default=None, gt=0.0, le=200.0)
    deadline: date | None = None
    cognitive_load: Literal["heavy", "medium", "light"] | None = None
    task_type: (
        Literal["assignment", "lab", "revision", "pyq_practice", "micro", "project"] | None
    ) = None
    status: Literal["todo", "in_progress", "done"] | None = None
    completed_hours: float | None = Field(default=None, ge=0.0)


class MonthlyTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    subject_id: int | None
    subject_code: str | None = None
    subject_name: str | None = None
    unit_id: int | None
    estimated_hours: float
    remaining_hours: float = 0.0
    deadline: date
    cognitive_load: str
    task_type: str
    status: str
    completed_hours: float
    crunch_boosted: bool = False
    created_at: datetime


class DailyScheduleBlockRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    schedule_date: date
    start_time: time
    end_time: time
    duration_mins: int = 0
    block_type: str  # class | meal | study | task | recovery | hackathon_prep
    title: str
    task_id: int | None
    subject_id: int | None
    subject_code: str | None = None
    hackathon_id: int | None
    status: str  # planned | completed | skipped | moved
    notes: str | None


class DailyScheduleBlockUpdate(BaseModel):
    status: Literal["planned", "completed", "skipped", "moved"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    start_time: time | None = None
    end_time: time | None = None
    notes: str | None = None


class MoveBlockRequest(BaseModel):
    target_date: date
    preferred_window: Literal["morning", "afternoon", "evening", "auto"] = "auto"


class AdaptiveDayRoutineResponse(BaseModel):
    schedule_date: date
    day_name: str
    is_holiday: bool
    holiday_reason: str | None
    day_weight: Literal["Free", "Light", "Moderate", "Heavy"]
    scheduled_class_hours: float
    planned_study_hours: float
    recommended_wake_up_time: time
    crunch_active_subjects: list[str]
    campus_gaps_detected: int
    blocks: list[DailyScheduleBlockRead]


class AcademicEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    event_type: Literal["exam", "holiday", "practical", "assignment", "viva"]
    subject_id: int | None = None
    event_date: date
    end_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    is_completed: bool = False
    description: str | None = None

    @model_validator(mode="after")
    def _validate_dates(self) -> "AcademicEventCreate":
        if self.end_date is not None and self.end_date < self.event_date:
            raise ValueError("end_date cannot be earlier than event_date")
        return self


class AcademicEventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    event_type: Literal["exam", "holiday", "practical", "assignment", "viva"] | None = None
    subject_id: int | None = None
    event_date: date | None = None
    end_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    is_completed: bool | None = None
    description: str | None = None


class AcademicEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    event_type: str
    subject_id: int | None
    subject_code: str | None = None
    subject_name: str | None = None
    event_date: date
    end_date: date | None
    start_time: time | None
    end_time: time | None
    is_completed: bool
    google_calendar_event_id: str | None
    reminder_state: dict[str, Any]
    description: str | None


class AssignmentTrackerItem(BaseModel):
    source: Literal["academic_event", "monthly_task"]
    id: int
    title: str
    item_type: str
    subject_id: int | None
    subject_code: str | None
    subject_name: str | None
    due_date: date
    days_remaining: int
    urgency_level: Literal["overdue", "critical_48h", "soon_7d", "upcoming", "completed"]
    is_completed: bool
    estimated_hours: float | None = None


class ExamCrunchAlert(BaseModel):
    event_id: int
    exam_title: str
    event_type: str
    exam_date: date
    days_until_exam: int
    subject_id: int
    subject_code: str
    subject_name: str
    completion_pct: float
    weighted_completion_pct: float
    remaining_topics: int
    remaining_high_pyq_topics: int
    remaining_estimated_hours: float
    slippage_risk_pct: float
    risk_level: Literal["low", "moderate", "high", "critical"]
    crunch_mode_active: bool
    headline: str


class CrunchModeToggleRequest(BaseModel):
    active: bool = True
    auto_rebalance_days: int = Field(default=7, ge=1, le=21)


class CrunchModeToggleResponse(BaseModel):
    subject_id: int
    subject_code: str
    crunch_mode_active: bool
    synthesized_pyq_tasks: int
    rebalanced_days: int
    message: str
