"""Pydantic v2 schemas for User Profile, Preferences, and Import/Export."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class MealWindowSchema(BaseModel):
    meal: str = Field(..., min_length=1, max_length=40)
    start: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end: str = Field(..., pattern=r"^\d{2}:\d{2}$")


class UserProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    college_name: str | None = Field(default=None, min_length=1, max_length=200)
    college_email: str | None = None
    semester: str | None = Field(default=None, min_length=1, max_length=64)

    wake_up_prep_buffer_mins: int | None = Field(default=None, ge=0, le=240)
    sleep_anchor_cap_time: time | None = None
    clear_sleep_anchor_cap: bool = False
    chronotype: Literal["morning", "afternoon", "night"] | None = None
    attendance_threshold: float | None = Field(default=None, gt=0.0, le=100.0)
    enrolled_lab_batch: str | None = None

    mess_meal_windows: list[MealWindowSchema] | None = None
    hackathon_domains: list[str] | None = None
    campus_city: str | None = None
    campus_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    campus_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    offline_travel_radius_km: float | None = Field(default=None, ge=0.0, le=5000.0)

    enabled_dashboard_modules: dict[str, bool] | None = None
    onboarding_completed: bool | None = None


class UserProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    college_name: str
    college_email: str | None
    semester: str

    wake_up_prep_buffer_mins: int
    sleep_anchor_cap_time: time | None
    chronotype: str
    attendance_threshold: float
    enrolled_lab_batch: str | None

    mess_meal_windows: list[dict[str, Any]]
    hackathon_domains: list[str]
    negative_theme_weights: dict[str, float]

    campus_city: str
    campus_lat: float | None
    campus_lng: float | None
    offline_travel_radius_km: float

    enabled_dashboard_modules: dict[str, bool]
    google_calendar_id: str | None
    onboarding_completed: bool
    updated_at: datetime
