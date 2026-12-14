"""User profile & preferences SQLAlchemy 2.0 ORM model."""

from __future__ import annotations

from datetime import datetime, time, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_MEAL_WINDOWS = [
    {"meal": "breakfast", "start": "08:00", "end": "08:45"},
    {"meal": "lunch", "start": "12:45", "end": "13:30"},
    {"meal": "snacks", "start": "17:15", "end": "17:45"},
    {"meal": "dinner", "start": "20:15", "end": "21:00"},
]

DEFAULT_DASHBOARD_MODULES = {
    "timeline": True,
    "beat_ai": True,
    "attendance": True,
    "exams": True,
    "ledger": True,
    "hackathons": True,
}


class UserProfile(Base):
    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), default="Student")
    college_name: Mapped[str] = mapped_column(String(200), default="Institute of Technology")
    college_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    semester: Mapped[str] = mapped_column(String(64), default="Semester 5 (CSE)")

    wake_up_prep_buffer_mins: Mapped[int] = mapped_column(Integer, default=45)
    sleep_anchor_cap_time: Mapped[time | None] = mapped_column(
        Time, nullable=True, default=time(9, 0)
    )
    chronotype: Mapped[str] = mapped_column(String(32), default="morning")
    attendance_threshold: Mapped[float] = mapped_column(Float, default=75.0)
    enrolled_lab_batch: Mapped[str | None] = mapped_column(String(32), nullable=True, default="B1")

    mess_meal_windows: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=lambda: list(DEFAULT_MEAL_WINDOWS)
    )
    hackathon_domains: Mapped[list[str]] = mapped_column(
        JSON, default=lambda: ["AI/ML", "Systems", "Developer Tools", "FinTech"]
    )
    negative_theme_weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)

    campus_city: Mapped[str] = mapped_column(String(100), default="Bengaluru")
    campus_lat: Mapped[float | None] = mapped_column(Float, nullable=True, default=12.9716)
    campus_lng: Mapped[float | None] = mapped_column(Float, nullable=True, default=77.5946)
    offline_travel_radius_km: Mapped[float] = mapped_column(Float, default=50.0)

    enabled_dashboard_modules: Mapped[dict[str, bool]] = mapped_column(
        JSON, default=lambda: dict(DEFAULT_DASHBOARD_MODULES)
    )
    google_calendar_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
