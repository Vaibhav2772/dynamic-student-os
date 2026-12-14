"""Hackathon Radar ORM model."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Hackathon(Base):
    __tablename__ = "hackathons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    source_platform: Mapped[str] = mapped_column(String(64), default="devfolio")
    url: Mapped[str] = mapped_column(String(1024))
    description: Mapped[str] = mapped_column(Text, default="")
    themes: Mapped[list[str]] = mapped_column(JSON, default=list)
    mode: Mapped[str] = mapped_column(String(32), default="online")  # online | offline | hybrid
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    registration_deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date)
    domain_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    clash_status: Mapped[str] = mapped_column(String(16), default="green")  # green | yellow | red
    clash_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_status: Mapped[str] = mapped_column(
        String(32), default="new"
    )  # new | interested | registered | ignored
    google_calendar_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
