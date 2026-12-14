"""Hostel IOU & Split Ledger REST Routes."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.integrations.n8n_client import dispatch_n8n_webhook
from app.models.ledger import IOUEntry, LedgerContact
from app.schemas.ledger import (
    DebtSimplifyRequest,
    DebtSimplifyResponse,
    GroupSplitCreate,
    IOUEntryCreate,
    IOUEntryRead,
    LedgerContactCreate,
    LedgerContactRead,
    LedgerContactUpdate,
    LedgerSummaryResponse,
    ReceiptCardResponse,
    SettlementCreate,
    SettlementRead,
    UPILinkResponse,
)
from app.services.ledger_service import (
    build_upi_deep_link,
    create_group_split,
    create_iou_entry_idempotent,
    generate_receipt_card,
    get_full_ledger_summary,
    process_recurring_hostel_splits,
    record_settlement,
    simplify_group_debts,
)

router = APIRouter(prefix="/api/ledger", tags=["ledger"])


@router.get("/contacts", response_model=list[LedgerContactRead])
def list_contacts(db: Session = Depends(get_db)) -> list[LedgerContactRead]:
    rows = db.scalars(select(LedgerContact).order_by(LedgerContact.name.asc())).all()
    return [LedgerContactRead.model_validate(r) for r in rows]


@router.post("/contacts", response_model=LedgerContactRead, status_code=201)
def create_contact(
    payload: LedgerContactCreate, db: Session = Depends(get_db)
) -> LedgerContactRead:
    clean_name = payload.name.strip()
    existing = db.scalars(
        select(LedgerContact).where(LedgerContact.name == clean_name)
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Contact '{clean_name}' already exists")

    contact = LedgerContact(
        name=clean_name,
        nickname=payload.nickname.strip() if payload.nickname else None,
        upi_id=payload.upi_id.strip() if payload.upi_id else None,
        phone_optional=payload.phone_optional.strip() if payload.phone_optional else None,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return LedgerContactRead.model_validate(contact)


@router.patch("/contacts/{contact_id}", response_model=LedgerContactRead)
def update_contact(
    contact_id: int, payload: LedgerContactUpdate, db: Session = Depends(get_db)
) -> LedgerContactRead:
    contact = db.get(LedgerContact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(contact, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(contact)
    return LedgerContactRead.model_validate(contact)


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    contact = db.get(LedgerContact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    db.delete(contact)
    db.commit()
    return {"deleted": True}


@router.get("/summary", response_model=LedgerSummaryResponse)
def read_ledger_summary(db: Session = Depends(get_db)) -> LedgerSummaryResponse:
    return get_full_ledger_summary(db)


@router.post("/entries", response_model=IOUEntryRead, status_code=201)
def create_entry(
    payload: IOUEntryCreate, db: Session = Depends(get_db)
) -> IOUEntryRead:
    return create_iou_entry_idempotent(db, payload)


@router.post("/entries/batch-sync")
def batch_sync_offline_entries(
    entries: list[IOUEntryCreate], db: Session = Depends(get_db)
) -> dict[str, Any]:
    synced = [create_iou_entry_idempotent(db, item) for item in entries]
    return {"synced_count": len(synced), "entries": [e.model_dump(mode="json") for e in synced]}


@router.post("/group-split", status_code=201)
def create_multi_person_split(
    payload: GroupSplitCreate, db: Session = Depends(get_db)
) -> dict[str, Any]:
    return create_group_split(db, payload)


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    entry = db.get(IOUEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="IOU entry not found")
    db.delete(entry)
    db.commit()
    return {"deleted": True}


@router.post("/settlements", response_model=SettlementRead, status_code=201)
def create_settlement(
    payload: SettlementCreate, db: Session = Depends(get_db)
) -> SettlementRead:
    return record_settlement(db, payload)


@router.post("/recurring/process")
def run_recurring_bills(
    ref_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return process_recurring_hostel_splits(db, ref_date=ref_date)


@router.post("/simplify", response_model=DebtSimplifyResponse)
def simplify_debts(
    payload: DebtSimplifyRequest, db: Session = Depends(get_db)
) -> DebtSimplifyResponse:
    return simplify_group_debts(db, payload)


@router.get("/upi-link/{contact_id}", response_model=UPILinkResponse)
def get_upi_link(
    contact_id: int,
    amount_inr: float | None = Query(default=None, gt=0.0),
    note: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> UPILinkResponse:
    return build_upi_deep_link(
        db, contact_id=contact_id, amount_override=amount_inr, note_override=note
    )


@router.get("/receipt-card/{contact_id}", response_model=ReceiptCardResponse)
def get_receipt_card(
    contact_id: int, db: Session = Depends(get_db)
) -> ReceiptCardResponse:
    return generate_receipt_card(db, contact_id=contact_id)


@router.get("/receipt-card/{contact_id}/png")
def download_receipt_card_png(
    contact_id: int, db: Session = Depends(get_db)
) -> FileResponse:
    card = generate_receipt_card(db, contact_id=contact_id)
    exports_root = get_settings().exports_dir.resolve()
    png_path = (exports_root / card.exported_png_filename).resolve()
    if not png_path.is_relative_to(exports_root) or not png_path.is_file():
        raise HTTPException(status_code=404, detail="Receipt PNG not found")
    return FileResponse(
        path=png_path,
        media_type="image/png",
        filename=card.exported_png_filename,
        content_disposition_type="attachment",
    )


@router.post("/dispatch-weekly-digest")
def dispatch_weekly_iou_digest(db: Session = Depends(get_db)) -> dict[str, Any]:
    summary = get_full_ledger_summary(db)
    payload = {
        "total_they_owe_inr": summary.total_they_owe_inr,
        "total_i_owe_inr": summary.total_i_owe_inr,
        "net_overall_inr": summary.net_overall_inr,
        "contacts": [
            {
                "name": c.contact.name,
                "upi_id": c.contact.upi_id,
                "net_balance_inr": c.net_balance_inr,
                "balance_label": c.balance_label,
            }
            for c in summary.contacts
            if abs(c.net_balance_inr) >= 0.01
        ],
    }
    hook = dispatch_n8n_webhook(
        channel="weekly_iou_digest",
        event_name="ledger.weekly_summary",
        payload=payload,
    )
    return {"summary": payload, "webhook": hook}
