"""Pydantic v2 schemas for Subjects, Timetable Slots, Overrides, and Dynamic Wake-Up."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SubjectCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=200)
    credits: float = Field(default=4.0, ge=0.0, le=20.0)
    is_elective: bool = False
    is_enrolled: bool = True
    lab_batch: str | None = None
    difficulty: int = Field(default=3, ge=1, le=5)
    target_grade: str = Field(default="A", min_length=1, max_length=8)
    internal_marks: float = Field(default=0.0, ge=0.0)
    internal_max_marks: float = Field(default=40.0, gt=0.0)
    end_sem_max_marks: float = Field(default=60.0, gt=0.0)


class SubjectUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    credits: float | None = Field(default=None, ge=0.0, le=20.0)
    is_elective: bool | None = None
    is_enrolled: bool | None = None
    lab_batch: str | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    target_grade: str | None = Field(default=None, min_length=1, max_length=8)
    internal_marks: float | None = Field(default=None, ge=0.0)
    internal_max_marks: float | None = Field(default=None, gt=0.0)
    end_sem_max_marks: float | None = Field(default=None, gt=0.0)
    crunch_mode_active: bool | None = None


class SubjectSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    slug: str
    credits: float
    is_elective: bool
    is_enrolled: bool
    lab_batch: str | None
    difficulty: int
    target_grade: str
    internal_marks: float
    internal_max_marks: float
    end_sem_max_marks: float
    crunch_mode_active: bool

    total_topics: int = 0
    completed_topics: int = 0
    completion_pct: float = 0.0
    weighted_completion_pct: float = 0.0
    materials_count: int = 0
    links_count: int = 0

    attended_classes: int = 0
    conducted_classes: int = 0
    attendance_pct: float = 100.0
    safe_skips: int = 0
    recovery_classes_needed: int | None = 0
    can_recover_attendance: bool = True


class TimetableSlotCreate(BaseModel):
    subject_id: int
    day_of_week: int = Field(..., ge=0, le=6)
    start_time: time
    end_time: time
    slot_type: Literal["lecture", "lab", "tutorial"] = "lecture"
    room: str | None = None
    batch_filter: str | None = None

    @model_validator(mode="after")
    def _validate_time_order(self) -> "TimetableSlotCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be strictly after start_time")
        return self


class TimetableSlotUpdate(BaseModel):
    subject_id: int | None = None
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    slot_type: Literal["lecture", "lab", "tutorial"] | None = None
    room: str | None = None
    batch_filter: str | None = None


class TimetableSlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    subject_code: str = ""
    subject_name: str = ""
    is_elective: bool = False
    is_enrolled: bool = True
    day_of_week: int
    start_time: time
    end_time: time
    slot_type: str
    room: str | None
    batch_filter: str | None


class EnrollmentFilterUpdate(BaseModel):
    enrolled_subject_ids: list[int]
    enrolled_lab_batch: str | None = None


class ScheduleOverrideCreate(BaseModel):
    override_date: date
    slot_id: int | None = None
    subject_id: int | None = None
    action: Literal["cancel", "reschedule", "holiday", "room_change"]
    details: dict[str, Any] = Field(default_factory=dict)
    source_notice_text: str | None = None
    is_confirmed: bool = True


class ScheduleOverrideRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    override_date: date
    slot_id: int | None
    subject_id: int | None
    action: str
    details: dict[str, Any]
    source_notice_text: str | None
    is_confirmed: bool
    created_at: datetime


class EffectiveDaySlot(BaseModel):
    slot_id: int | None
    subject_id: int
    subject_code: str
    subject_name: str
    start_time: time
    end_time: time
    slot_type: str
    room: str | None
    batch_filter: str | None
    status: Literal["active", "cancelled", "rescheduled", "extra", "room_changed"] = "active"
    override_note: str | None = None
    attendance_status: Literal["attended", "missed", "cancelled"] | None = None


class WakeUpCalculation(BaseModel):
    target_date: date
    is_holiday: bool
    has_classes: bool
    first_class_time: time | None
    prep_buffer_mins: int
    sleep_anchor_cap_time: time | None
    raw_wake_up_time: time | None
    recommended_wake_up_time: time
    capped_by_sleep_anchor: bool
    explanation: str


class DayTimetableResponse(BaseModel):
    target_date: date
    day_of_week: int
    day_name: str
    is_holiday: bool
    holiday_reason: str | None = None
    active_class_hours: float
    day_weight: Literal["Free", "Light", "Moderate", "Heavy"]
    wake_up: WakeUpCalculation
    slots: list[EffectiveDaySlot]
    overrides: list[ScheduleOverrideRead]
