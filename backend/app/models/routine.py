"""Monthly tasks, daily adaptive schedule blocks, and academic events ORM models."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MonthlyTask(Base):
    __tablename__ = "monthly_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("syllabus_units.id", ondelete="SET NULL"), nullable=True
    )
    estimated_hours: Mapped[float] = mapped_column(Float, default=2.0)
    deadline: Mapped[date] = mapped_column(Date, index=True)
    cognitive_load: Mapped[str] = mapped_column(String(32), default="medium")  # heavy/medium/light
    task_type: Mapped[str] = mapped_column(String(64), default="revision")
    status: Mapped[str] = mapped_column(String(32), default="todo")  # todo/in_progress/done
    completed_hours: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class DailyScheduleBlock(Base):
    __tablename__ = "daily_schedule_blocks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    schedule_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    block_type: Mapped[str] = mapped_column(
        String(32)
    )  # class | meal | study | task | recovery | hackathon_prep
    title: Mapped[str] = mapped_column(String(255), default="")
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("monthly_tasks.id", ondelete="SET NULL"), nullable=True
    )
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    hackathon_id: Mapped[int | None] = mapped_column(
        ForeignKey("hackathons.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="planned")  # planned/completed/skipped/moved
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class AcademicEvent(Base):
    __tablename__ = "academic_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    event_type: Mapped[str] = mapped_column(
        String(32), index=True
    )  # exam | holiday | practical | assignment | viva
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    google_calendar_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reminder_state: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {"14d_sent": False, "7d_sent": False, "48h_sent": False},
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
