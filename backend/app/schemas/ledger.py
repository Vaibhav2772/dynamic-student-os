"""Pydantic v2 schemas for Hostel IOU & Split Ledger, Settlements, Debt Simplification, UPI & Receipts."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LedgerContactCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    nickname: str | None = Field(default=None, max_length=80)
    upi_id: str | None = Field(default=None, max_length=120)
    phone_optional: str | None = Field(default=None, max_length=32)


class LedgerContactUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    nickname: str | None = Field(default=None, max_length=80)
    upi_id: str | None = Field(default=None, max_length=120)
    phone_optional: str | None = Field(default=None, max_length=32)


class LedgerContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    nickname: str | None
    upi_id: str | None
    phone_optional: str | None


class IOUEntryCreate(BaseModel):
    contact_id: int | None = None
    contact_name: str | None = Field(default=None, max_length=120)
    amount_inr: float = Field(..., gt=0.0, le=1000000.0)
    direction: Literal["i_owe", "they_owe"]
    category: str = Field(default="food", min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=255)
    entry_date: date | None = None
    group_split_id: str | None = None
    is_recurring: bool = False
    recurrence_day: int | None = Field(default=None, ge=1, le=28)
    client_offline_id: str | None = Field(default=None, max_length=128)


class IOUEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    contact_name: str = ""
    amount_inr: float
    direction: str
    category: str
    note: str | None
    entry_date: date
    group_split_id: str | None
    is_recurring: bool
    recurrence_day: int | None
    last_generated_month: str | None
    client_offline_id: str | None


class GroupSplitParticipantShare(BaseModel):
    contact_id: int | None = None
    contact_name: str | None = None
    amount_inr: float = Field(..., gt=0.0, le=1000000.0)
    direction: Literal["i_owe", "they_owe"] = "they_owe"
    note: str | None = None


class GroupSplitCreate(BaseModel):
    category: str = Field(default="food", min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=255)
    entry_date: date | None = None
    is_recurring: bool = False
    recurrence_day: int | None = Field(default=None, ge=1, le=28)
    splits: list[GroupSplitParticipantShare] = Field(..., min_length=1)


class SettlementCreate(BaseModel):
    contact_id: int
    amount_inr: float = Field(..., gt=0.0, le=1000000.0)
    direction: Literal["i_paid", "they_paid"]
    settlement_date: date | None = None
    method: Literal["upi", "cash", "offset"] = "upi"
    note: str | None = Field(default=None, max_length=255)


class SettlementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    contact_name: str = ""
    amount_inr: float
    direction: str
    settlement_date: date
    method: str
    note: str | None


class ContactLedgerSummary(BaseModel):
    contact: LedgerContactRead
    total_they_owe_inr: float
    total_i_owe_inr: float
    total_i_paid_inr: float
    total_they_paid_inr: float
    net_balance_inr: float  # > 0: contact owes user; < 0: user owes contact
    balance_label: str
    entries: list[IOUEntryRead]
    settlements: list[SettlementRead]


class LedgerSummaryResponse(BaseModel):
    total_they_owe_inr: float
    total_i_owe_inr: float
    net_overall_inr: float
    contacts_count: int
    recurring_templates_count: int
    contacts: list[ContactLedgerSummary]


class DebtEdgeInput(BaseModel):
    from_person: str = Field(..., min_length=1, max_length=120)
    to_person: str = Field(..., min_length=1, max_length=120)
    amount_inr: float = Field(..., gt=0.0)


class ParticipantBalanceInput(BaseModel):
    participant: str = Field(..., min_length=1, max_length=120)
    net_balance_inr: float  # > 0 receives money, < 0 pays money


class DebtSimplifyRequest(BaseModel):
    debts: list[DebtEdgeInput] = Field(default_factory=list)
    balances: list[ParticipantBalanceInput] = Field(default_factory=list)


class SimplifiedTransfer(BaseModel):
    from_person: str
    to_person: str
    amount_inr: float


class DebtSimplifyResponse(BaseModel):
    original_count: int
    minimized_count: int
    transfers: list[SimplifiedTransfer]


class UPILinkResponse(BaseModel):
    contact_id: int
    contact_name: str
    upi_id: str | None
    amount_inr: float
    direction: Literal["i_owe", "they_owe", "settled"]
    note: str
    upi_uri: str | None


class ReceiptCardResponse(BaseModel):
    contact_id: int
    contact_name: str
    net_balance_inr: float
    balance_label: str
    upi_uri: str | None
    itemized_text: str
    png_download_url: str
    exported_png_filename: str
