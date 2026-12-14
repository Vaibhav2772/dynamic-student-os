"""Pydantic v2 schemas for Agno AI Agents and structured output_schema proposals."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.routine import AdaptiveDayRoutineResponse


class ParsedSubjectItem(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=200)
    credits: float = Field(default=4.0, ge=0.0, le=20.0)
    is_elective: bool = False
    lab_batch: str | None = None


class ParsedTimetableSlot(BaseModel):
    subject_code: str = Field(..., min_length=1, max_length=32)
    day_of_week: int = Field(..., ge=0, le=6)
    start_time: str = Field(..., description="24-hour HH:MM format, e.g. '09:00'")
    end_time: str = Field(..., description="24-hour HH:MM format, e.g. '10:00'")
    slot_type: Literal["lecture", "lab", "tutorial"] = "lecture"
    room: str | None = None
    batch_filter: str | None = None


class TimetableParseProposal(BaseModel):
    subjects: list[ParsedSubjectItem] = Field(default_factory=list)
    slots: list[ParsedTimetableSlot] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str = ""


class TimetableApplyRequest(BaseModel):
    subjects: list[ParsedSubjectItem] = Field(default_factory=list)
    slots: list[ParsedTimetableSlot] = Field(default_factory=list)
    enrolled_subject_codes: list[str] | None = None
    enrolled_lab_batch: str | None = None
    replace_existing_slots: bool = False


class ProposedScheduleOverride(BaseModel):
    override_date: str = Field(..., description="ISO date YYYY-MM-DD")
    subject_code: str | None = None
    slot_id: int | None = None
    action: Literal["cancel", "reschedule", "holiday", "room_change"]
    new_start_time: str | None = Field(default=None, description="24-hour HH:MM if rescheduled")
    new_end_time: str | None = Field(default=None, description="24-hour HH:MM if rescheduled")
    new_room: str | None = None
    reason: str = ""


class NoticeOverrideProposal(BaseModel):
    overrides: list[ProposedScheduleOverride] = Field(default_factory=list)
    confidence_note: str = ""
    summary: str = ""


class NoticeOverrideApplyRequest(BaseModel):
    overrides: list[ProposedScheduleOverride] = Field(default_factory=list)
    source_notice_text: str | None = None


class RescheduleChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    reference_date: date | None = None
    session_id: str = Field(default="student-os-rescheduler", min_length=1, max_length=128)


class ToolActionLog(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_summary: str


class RescheduleChatResponse(BaseModel):
    reply: str
    model_used: str
    session_id: str
    actions_executed: list[ToolActionLog] = Field(default_factory=list)
    affected_dates: list[str] = Field(default_factory=list)
    updated_routines: list[AdaptiveDayRoutineResponse] = Field(default_factory=list)


class ProposedIOUSplitItem(BaseModel):
    contact_name: str = Field(..., min_length=1, max_length=120)
    matched_contact_id: int | None = None
    amount_inr: float = Field(..., gt=0)
    direction: Literal["i_owe", "they_owe"]
    note: str | None = None


class SplitProposal(BaseModel):
    total_amount_inr: float = Field(..., gt=0)
    paid_by: Literal["me", "other"] = "me"
    category: Literal[
        "food", "groceries", "utilities", "transport", "printouts", "trip", "other"
    ] = "food"
    entry_date: str | None = Field(default=None, description="ISO date YYYY-MM-DD")
    note: str = ""
    splits: list[ProposedIOUSplitItem] = Field(default_factory=list)
    summary: str = ""
    arithmetic_warnings: list[str] = Field(default_factory=list)


class AgentStatusResponse(BaseModel):
    gemini_key_configured: bool
    primary_model: str
    fallback_models: list[str]
    agno_db_path: str
