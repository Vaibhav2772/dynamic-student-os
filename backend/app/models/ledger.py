"""Hostel IOU & Split Ledger ORM models."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class LedgerContact(Base):
    __tablename__ = "ledger_contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    nickname: Mapped[str | None] = mapped_column(String(80), nullable=True)
    upi_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone_optional: Mapped[str | None] = mapped_column(String(32), nullable=True)


class IOUEntry(Base):
    __tablename__ = "iou_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_contacts.id", ondelete="CASCADE"), index=True
    )
    amount_inr: Mapped[float] = mapped_column(Float)
    direction: Mapped[str] = mapped_column(String(16))  # i_owe | they_owe
    category: Mapped[str] = mapped_column(String(64), default="food")
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    group_split_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    recurrence_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_generated_month: Mapped[str | None] = mapped_column(String(16), nullable=True)
    client_offline_id: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True, index=True
    )


class Settlement(Base):
    __tablename__ = "settlements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("ledger_contacts.id", ondelete="CASCADE"), index=True
    )
    amount_inr: Mapped[float] = mapped_column(Float)
    direction: Mapped[str] = mapped_column(String(16))  # i_paid | they_paid
    settlement_date: Mapped[date] = mapped_column(Date, index=True)
    method: Mapped[str] = mapped_column(String(32), default="upi")  # upi | cash | offset
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
