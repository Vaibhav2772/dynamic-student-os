"""ML Study Sessions and Daily Habit Summaries ORM models."""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class StudySession(Base):
    __tablename__ = "study_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("monthly_tasks.id", ondelete="SET NULL"), nullable=True
    )
    task_type: Mapped[str] = mapped_column(String(64), default="revision")
    started_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ended_at: Mapped[datetime] = mapped_column(DateTime)
    planned_mins: Mapped[float] = mapped_column(Float)
    actual_mins: Mapped[float] = mapped_column(Float)
    completed_without_early_exit: Mapped[bool] = mapped_column(Boolean, default=True)
    hour_of_day: Mapped[int] = mapped_column(Integer)
    day_type: Mapped[str] = mapped_column(String(32), default="moderate")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyHabitSummary(Base):
    __tablename__ = "daily_habit_summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    summary_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    day_type: Mapped[str] = mapped_column(String(32))
    scheduled_class_hours: Mapped[float] = mapped_column(Float, default=0.0)
    total_study_hours: Mapped[float] = mapped_column(Float, default=0.0)
    predicted_study_hours: Mapped[float] = mapped_column(Float, default=0.0)
    beat_ai_won: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    wake_up_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    days_to_nearest_exam: Mapped[int] = mapped_column(Integer, default=30)
