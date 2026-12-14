"""Pydantic v2 schemas for Focus Timer Study Sessions, Beat the AI, and ML Insights."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StudySessionCreate(BaseModel):
    subject_id: int | None = None
    task_id: int | None = None
    task_type: str = Field(default="revision", min_length=1, max_length=64)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    planned_mins: float = Field(..., gt=0.0, le=600.0)
    actual_mins: float = Field(..., gt=0.0, le=600.0)
    completed_without_early_exit: bool = True
    hour_of_day: int | None = Field(default=None, ge=0, le=23)


class StudySessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    subject_code: str | None = None
    task_id: int | None
    task_type: str
    started_at: datetime
    ended_at: datetime
    planned_mins: float
    actual_mins: float
    completed_without_early_exit: bool
    hour_of_day: int
    day_type: str
    is_synthetic: bool


class DailyHabitHistoryPoint(BaseModel):
    summary_date: date
    day_type: str
    scheduled_class_hours: float
    predicted_study_hours: float
    total_study_hours: float
    beat_ai_won: bool | None


class BeatTheAITodayResponse(BaseModel):
    summary_date: date
    day_type: str
    is_holiday: bool
    scheduled_class_hours: float
    predicted_study_hours: float
    logged_study_hours: float
    progress_pct: float
    remaining_to_beat_hours: float
    beat_ai_won: bool
    win_streak: int
    recommended_block_mins: int
    headline: str
    history_14d: list[DailyHabitHistoryPoint]


class SessionLogResponse(BaseModel):
    session: StudySessionRead
    beat_ai_today: BeatTheAITodayResponse
    updated_time_ratio: float
    updated_focus_prob: float
    updated_optimal_block_mins: int


class PeakFocusCell(BaseModel):
    day_of_week: int
    day_name: str
    hour_of_day: int
    focus_probability: float


class HourlyFocusPoint(BaseModel):
    hour_of_day: int
    label: str
    avg_focus_probability: float


class SubjectMLMetric(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    difficulty: int
    time_estimation_ratio: float
    sample_count: int
    optimal_block_mins: int
    crunch_mode_active: bool


class SlippageRiskMetric(BaseModel):
    event_id: int
    exam_title: str
    exam_date: date
    days_until_exam: int
    subject_id: int
    subject_code: str
    subject_name: str
    completion_pct: float
    remaining_raw_hours: float
    remaining_corrected_hours: float
    predicted_capacity_hours: float
    slippage_risk_pct: float
    risk_level: str


class MLInsightsResponse(BaseModel):
    beat_ai_today: BeatTheAITodayResponse
    peak_focus_heatmap: list[PeakFocusCell]
    hourly_focus_curve: list[HourlyFocusPoint]
    top_focus_windows: list[str]
    subject_metrics: list[SubjectMLMetric]
    slippage_risks: list[SlippageRiskMetric]
    model_metadata: dict[str, Any]
