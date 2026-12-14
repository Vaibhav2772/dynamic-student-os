"""Subject Hub, Syllabus Units/Topics, Lecture Links, Study Materials, and Attendance Logs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.timetable import Subject


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SyllabusUnit(Base):
    __tablename__ = "syllabus_units"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    unit_number: Mapped[int] = mapped_column(Integer)
    slug: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(255))
    order_index: Mapped[int] = mapped_column(Integer, default=1)

    subject: Mapped["Subject"] = relationship(back_populates="units")
    topics: Mapped[list["SyllabusTopic"]] = relationship(
        back_populates="unit",
        cascade="all, delete-orphan",
        order_by="SyllabusTopic.order_index",
    )


class SyllabusTopic(Base):
    __tablename__ = "syllabus_topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    unit_id: Mapped[int] = mapped_column(
        ForeignKey("syllabus_units.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    exam_weight: Mapped[str] = mapped_column(
        String(32), default="medium"
    )  # high_pyq | medium | low
    estimated_mins: Mapped[int] = mapped_column(Integer, default=45)
    order_index: Mapped[int] = mapped_column(Integer, default=1)

    unit: Mapped["SyllabusUnit"] = relationship(back_populates="topics")


class LectureLink(Base):
    __tablename__ = "lecture_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("syllabus_units.id", ondelete="CASCADE"), nullable=True
    )
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(1024))
    platform: Mapped[str] = mapped_column(String(64), default="youtube")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    subject: Mapped["Subject"] = relationship(back_populates="lecture_links")


class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    unit_id: Mapped[int] = mapped_column(
        ForeignKey("syllabus_units.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    relative_local_path: Mapped[str] = mapped_column(String(512), unique=True)
    file_type: Mapped[str] = mapped_column(String(32))  # pdf | markdown | image | slides | other
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    subject: Mapped["Subject"] = relationship(back_populates="study_materials")


class AttendanceLog(Base):
    __tablename__ = "attendance_logs"
    __table_args__ = (
        UniqueConstraint(
            "subject_id",
            "class_date",
            "slot_id",
            name="uq_attendance_subject_date_slot",
        ),
        Index(
            "uq_attendance_subject_date_null_slot",
            "subject_id",
            "class_date",
            unique=True,
            sqlite_where=text("slot_id IS NULL"),
            postgresql_where=text("slot_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    class_date: Mapped[date] = mapped_column(Date, index=True)
    slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("timetable_slots.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32))  # attended | missed | cancelled

    subject: Mapped["Subject"] = relationship(back_populates="attendance_logs")
