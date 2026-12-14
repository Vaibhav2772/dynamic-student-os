"""Export all normalized SQLAlchemy 2.0 models for metadata registration."""

from app.models.hackathon import Hackathon
from app.models.ledger import IOUEntry, LedgerContact, Settlement
from app.models.ml_logs import DailyHabitSummary, StudySession
from app.models.profile import UserProfile
from app.models.routine import AcademicEvent, DailyScheduleBlock, MonthlyTask
from app.models.subject_hub import (
    AttendanceLog,
    LectureLink,
    StudyMaterial,
    SyllabusTopic,
    SyllabusUnit,
)
from app.models.timetable import ScheduleOverride, Subject, TimetableSlot

__all__ = [
    "UserProfile",
    "Subject",
    "TimetableSlot",
    "ScheduleOverride",
    "MonthlyTask",
    "DailyScheduleBlock",
    "AcademicEvent",
    "SyllabusUnit",
    "SyllabusTopic",
    "LectureLink",
    "StudyMaterial",
    "AttendanceLog",
    "StudySession",
    "DailyHabitSummary",
    "LedgerContact",
    "IOUEntry",
    "Settlement",
    "Hackathon",
]
