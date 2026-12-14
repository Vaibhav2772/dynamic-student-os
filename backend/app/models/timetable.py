"""Subjects, Timetable Slots, and Schedule Overrides ORM models."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import TYPE_CHECKING, Any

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.subject_hub import AttendanceLog, LectureLink, StudyMaterial, SyllabusUnit


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    credits: Mapped[float] = mapped_column(Float, default=4.0)

    is_elective: Mapped[bool] = mapped_column(Boolean, default=False)
    is_enrolled: Mapped[bool] = mapped_column(Boolean, default=True)
    lab_batch: Mapped[str | None] = mapped_column(String(32), nullable=True)
    difficulty: Mapped[int] = mapped_column(Integer, default=3)

    target_grade: Mapped[str] = mapped_column(String(8), default="A")
    internal_marks: Mapped[float] = mapped_column(Float, default=0.0)
    internal_max_marks: Mapped[float] = mapped_column(Float, default=40.0)
    end_sem_max_marks: Mapped[float] = mapped_column(Float, default=60.0)
    crunch_mode_active: Mapped[bool] = mapped_column(Boolean, default=False)

    slots: Mapped[list["TimetableSlot"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    units: Mapped[list["SyllabusUnit"]] = relationship(
        back_populates="subject",
        cascade="all, delete-orphan",
        order_by="SyllabusUnit.order_index",
    )
    lecture_links: Mapped[list["LectureLink"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    study_materials: Mapped[list["StudyMaterial"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )
    attendance_logs: Mapped[list["AttendanceLog"]] = relationship(
        back_populates="subject", cascade="all, delete-orphan"
    )


class TimetableSlot(Base):
    __tablename__ = "timetable_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer, index=True)  # 0 = Monday .. 6 = Sunday
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    slot_type: Mapped[str] = mapped_column(String(32), default="lecture")  # lecture/lab/tutorial
    room: Mapped[str | None] = mapped_column(String(64), nullable=True)
    batch_filter: Mapped[str | None] = mapped_column(String(32), nullable=True)

    subject: Mapped["Subject"] = relationship(back_populates="slots")


class ScheduleOverride(Base):
    __tablename__ = "schedule_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    override_date: Mapped[date] = mapped_column(Date, index=True)
    slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("timetable_slots.id", ondelete="SET NULL"), nullable=True
    )
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(
        String(32)
    )  # cancel | reschedule | holiday | room_change
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_notice_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
