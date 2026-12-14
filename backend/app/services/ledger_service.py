"""Deterministic Hostel IOU Ledger, Exact Decimal Balances, Debt Simplifier, UPI URI & PNG Receipt Engine."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException
from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.ledger import IOUEntry, LedgerContact, Settlement
from app.schemas.ledger import (
    ContactLedgerSummary,
    DebtSimplifyRequest,
    DebtSimplifyResponse,
    GroupSplitCreate,
    IOUEntryCreate,
    IOUEntryRead,
    LedgerContactRead,
    LedgerSummaryResponse,
    ReceiptCardResponse,
    SettlementCreate,
    SettlementRead,
    SimplifiedTransfer,
    UPILinkResponse,
)
from app.services.timetable_service import get_or_create_profile, slugify

TWO_DP = Decimal("0.01")


def _d(val: float | int | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _resolve_or_create_contact(
    db: Session, contact_id: int | None, contact_name: str | None
) -> LedgerContact:
    if contact_id is not None:
        contact = db.get(LedgerContact, contact_id)
        if contact is None:
            raise HTTPException(status_code=404, detail=f"Contact #{contact_id} not found")
        return contact

    clean_name = (contact_name or "").strip()
    if not clean_name:
        raise HTTPException(
            status_code=400, detail="Either contact_id or contact_name is required"
        )

    # Case-insensitive match on existing name or nickname to avoid duplicates
    all_contacts = db.scalars(select(LedgerContact)).all()
    key = clean_name.lower()
    for c in all_contacts:
        if c.name.strip().lower() == key or (c.nickname and c.nickname.strip().lower() == key):
            return c

    new_c = LedgerContact(name=clean_name)
    db.add(new_c)
    db.flush()
    return new_c


def create_iou_entry_idempotent(db: Session, payload: IOUEntryCreate) -> IOUEntryRead:
    """Create a 1-on-1 IOU entry with idempotent `client_offline_id` handling for offline PWA sync."""
    if payload.client_offline_id:
        existing = db.scalars(
            select(IOUEntry).where(IOUEntry.client_offline_id == payload.client_offline_id)
        ).first()
        if existing is not None:
            c = db.get(LedgerContact, existing.contact_id)
            return IOUEntryRead(
                **{
                    k: getattr(existing, k)
                    for k in (
                        "id",
                        "contact_id",
                        "amount_inr",
                        "direction",
                        "category",
                        "note",
                        "entry_date",
                        "group_split_id",
                        "is_recurring",
                        "recurrence_day",
                        "last_generated_month",
                        "client_offline_id",
                    )
                },
                contact_name=c.name if c else "",
            )

    contact = _resolve_or_create_contact(db, payload.contact_id, payload.contact_name)
    entry_d = payload.entry_date or date.today()
    entry = IOUEntry(
        contact_id=contact.id,
        amount_inr=float(_d(payload.amount_inr)),
        direction=payload.direction,
        category=payload.category.strip().lower(),
        note=payload.note.strip() if payload.note else None,
        entry_date=entry_d,
        group_split_id=payload.group_split_id,
        is_recurring=payload.is_recurring,
        recurrence_day=payload.recurrence_day if payload.is_recurring else None,
        last_generated_month=entry_d.strftime("%Y-%m") if payload.is_recurring else None,
        client_offline_id=payload.client_offline_id,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return IOUEntryRead(
        id=entry.id,
        contact_id=entry.contact_id,
        contact_name=contact.name,
        amount_inr=entry.amount_inr,
        direction=entry.direction,
        category=entry.category,
        note=entry.note,
        entry_date=entry.entry_date,
        group_split_id=entry.group_split_id,
        is_recurring=entry.is_recurring,
        recurrence_day=entry.recurrence_day,
        last_generated_month=entry.last_generated_month,
        client_offline_id=entry.client_offline_id,
    )


def create_group_split(db: Session, payload: GroupSplitCreate) -> dict[str, Any]:
    split_uuid = f"split-{uuid.uuid4().hex[:12]}"
    entry_d = payload.entry_date or date.today()
    created: list[IOUEntryRead] = []

    for share in payload.splits:
        contact = _resolve_or_create_contact(db, share.contact_id, share.contact_name)
        entry = IOUEntry(
            contact_id=contact.id,
            amount_inr=float(_d(share.amount_inr)),
            direction=share.direction,
            category=payload.category.strip().lower(),
            note=(share.note or payload.note or "").strip() or None,
            entry_date=entry_d,
            group_split_id=split_uuid,
            is_recurring=payload.is_recurring,
            recurrence_day=payload.recurrence_day if payload.is_recurring else None,
            last_generated_month=entry_d.strftime("%Y-%m") if payload.is_recurring else None,
        )
        db.add(entry)
        db.flush()
        created.append(
            IOUEntryRead(
                id=entry.id,
                contact_id=entry.contact_id,
                contact_name=contact.name,
                amount_inr=entry.amount_inr,
                direction=entry.direction,
                category=entry.category,
                note=entry.note,
                entry_date=entry.entry_date,
                group_split_id=entry.group_split_id,
                is_recurring=entry.is_recurring,
                recurrence_day=entry.recurrence_day,
                last_generated_month=entry.last_generated_month,
                client_offline_id=entry.client_offline_id,
            )
        )

    db.commit()
    return {
        "group_split_id": split_uuid,
        "entries_created": len(created),
        "entries": [e.model_dump(mode="json") for e in created],
    }


def record_settlement(db: Session, payload: SettlementCreate) -> SettlementRead:
    """
    Record a cash, UPI, or offset settlement strictly in `settlements`.
    Offset settlements are NEVER mirrored into `iou_entries`, eliminating any double-counting.
    """
    contact = db.get(LedgerContact, payload.contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Ledger contact not found")

    settlement = Settlement(
        contact_id=contact.id,
        amount_inr=float(_d(payload.amount_inr)),
        direction=payload.direction,
        settlement_date=payload.settlement_date or date.today(),
        method=payload.method,
        note=payload.note.strip() if payload.note else None,
    )
    db.add(settlement)
    db.commit()
    db.refresh(settlement)

    return SettlementRead(
        id=settlement.id,
        contact_id=settlement.contact_id,
        contact_name=contact.name,
        amount_inr=settlement.amount_inr,
        direction=settlement.direction,
        settlement_date=settlement.settlement_date,
        method=settlement.method,
        note=settlement.note,
    )


def compute_contact_summary(
    db: Session, contact: LedgerContact
) -> ContactLedgerSummary:
    entries = db.scalars(
        select(IOUEntry)
        .where(IOUEntry.contact_id == contact.id)
        .order_by(IOUEntry.entry_date.desc(), IOUEntry.id.desc())
    ).all()
    settlements = db.scalars(
        select(Settlement)
        .where(Settlement.contact_id == contact.id)
        .order_by(Settlement.settlement_date.desc(), Settlement.id.desc())
    ).all()

    they_owe = sum((_d(e.amount_inr) for e in entries if e.direction == "they_owe"), Decimal("0.00"))
    i_owe = sum((_d(e.amount_inr) for e in entries if e.direction == "i_owe"), Decimal("0.00"))
    i_paid = sum((_d(s.amount_inr) for s in settlements if s.direction == "i_paid"), Decimal("0.00"))
    they_paid = sum((_d(s.amount_inr) for s in settlements if s.direction == "they_paid"), Decimal("0.00"))

    # Positive net => friend owes user; Negative net => user owes friend
    net = (they_owe - i_owe + i_paid - they_paid).quantize(TWO_DP, rounding=ROUND_HALF_UP)

    if net > Decimal("0.00"):
        label = f"Owes you ₹{net:.2f}"
    elif net < Decimal("0.00"):
        label = f"You owe ₹{abs(net):.2f}"
    else:
        label = "Settled up (₹0.00)"

    return ContactLedgerSummary(
        contact=LedgerContactRead.model_validate(contact),
        total_they_owe_inr=float(they_owe),
        total_i_owe_inr=float(i_owe),
        total_i_paid_inr=float(i_paid),
        total_they_paid_inr=float(they_paid),
        net_balance_inr=float(net),
        balance_label=label,
        entries=[
            IOUEntryRead(
                id=e.id,
                contact_id=e.contact_id,
                contact_name=contact.name,
                amount_inr=e.amount_inr,
                direction=e.direction,
                category=e.category,
                note=e.note,
                entry_date=e.entry_date,
                group_split_id=e.group_split_id,
                is_recurring=e.is_recurring,
                recurrence_day=e.recurrence_day,
                last_generated_month=e.last_generated_month,
                client_offline_id=e.client_offline_id,
            )
            for e in entries
        ],
        settlements=[
            SettlementRead(
                id=s.id,
                contact_id=s.contact_id,
                contact_name=contact.name,
                amount_inr=s.amount_inr,
                direction=s.direction,
                settlement_date=s.settlement_date,
                method=s.method,
                note=s.note,
            )
            for s in settlements
        ],
    )


def get_full_ledger_summary(db: Session) -> LedgerSummaryResponse:
    contacts = db.scalars(select(LedgerContact).order_by(LedgerContact.name.asc())).all()
    summaries = [compute_contact_summary(db, c) for c in contacts]
    summaries.sort(key=lambda item: abs(item.net_balance_inr), reverse=True)

    tot_they = sum((_d(s.net_balance_inr) for s in summaries if s.net_balance_inr > 0), Decimal("0.00"))
    tot_i = sum((_d(abs(s.net_balance_inr)) for s in summaries if s.net_balance_inr < 0), Decimal("0.00"))
    net_all = (tot_they - tot_i).quantize(TWO_DP, rounding=ROUND_HALF_UP)

    recurring_count = len(
        db.scalars(select(IOUEntry).where(IOUEntry.is_recurring.is_(True))).all()
    )

    return LedgerSummaryResponse(
        total_they_owe_inr=float(tot_they),
        total_i_owe_inr=float(tot_i),
        net_overall_inr=float(net_all),
        contacts_count=len(contacts),
        recurring_templates_count=recurring_count,
        contacts=summaries,
    )


def process_recurring_hostel_splits(
    db: Session, ref_date: date | None = None
) -> dict[str, Any]:
    """
    Idempotently materialize monthly recurring hostel splits (Wi-Fi, water cans, electricity)
    when `ref_date.day >= recurrence_day` and the current `YYYY-MM` has not yet been generated.
    """
    today = ref_date or date.today()
    ym = today.strftime("%Y-%m")
    templates = db.scalars(
        select(IOUEntry).where(
            IOUEntry.is_recurring.is_(True),
            IOUEntry.recurrence_day.is_not(None),
        )
    ).all()

    generated: list[dict[str, Any]] = []
    for tpl in templates:
        if tpl.recurrence_day is None or today.day < tpl.recurrence_day:
            continue
        if tpl.last_generated_month == ym:
            continue

        offline_key = f"recurring-{tpl.id}-{ym}"
        already = db.scalars(
            select(IOUEntry).where(IOUEntry.client_offline_id == offline_key)
        ).first()
        if already is not None:
            tpl.last_generated_month = ym
            continue

        bill_date = date(today.year, today.month, min(28, tpl.recurrence_day))
        entry = IOUEntry(
            contact_id=tpl.contact_id,
            amount_inr=tpl.amount_inr,
            direction=tpl.direction,
            category=tpl.category,
            note=f"{tpl.note or 'Recurring hostel split'} ({ym})",
            entry_date=bill_date,
            group_split_id=tpl.group_split_id,
            is_recurring=False,
            recurrence_day=None,
            client_offline_id=offline_key,
        )
        db.add(entry)
        tpl.last_generated_month = ym
        db.flush()
        generated.append(
            {
                "entry_id": entry.id,
                "template_id": tpl.id,
                "contact_id": tpl.contact_id,
                "amount_inr": entry.amount_inr,
                "month": ym,
            }
        )

    db.commit()
    return {
        "processed_month": ym,
        "generated_count": len(generated),
        "generated_entries": generated,
    }


def simplify_group_debts(
    db: Session, payload: DebtSimplifyRequest
) -> DebtSimplifyResponse:
    """
    Deterministic greedy cash-flow minimization algorithm using exact Decimal arithmetic.
    Matches largest creditor with largest debtor iteratively to minimize total transfers.
    """
    net_by_person: dict[str, Decimal] = {}
    original_count = 0

    if payload.debts:
        original_count = len(payload.debts)
        for edge in payload.debts:
            amt = _d(edge.amount_inr)
            f_name = edge.from_person.strip()
            t_name = edge.to_person.strip()
            if f_name == t_name:
                continue
            net_by_person[f_name] = net_by_person.get(f_name, Decimal("0.00")) - amt
            net_by_person[t_name] = net_by_person.get(t_name, Decimal("0.00")) + amt
    elif payload.balances:
        original_count = len(payload.balances)
        for b in payload.balances:
            p = b.participant.strip()
            net_by_person[p] = net_by_person.get(p, Decimal("0.00")) + _d(b.net_balance_inr)
    else:
        # Default to current user's active hostel ledger balances
        me_name = get_or_create_profile(db).full_name or "Me"
        ledger = get_full_ledger_summary(db)
        for cs in ledger.contacts:
            if abs(cs.net_balance_inr) < 0.01:
                continue
            original_count += 1
            amt = _d(cs.net_balance_inr)
            # cs.net_balance_inr > 0 => contact owes me
            net_by_person[me_name] = net_by_person.get(me_name, Decimal("0.00")) + amt
            net_by_person[cs.contact.name] = (
                net_by_person.get(cs.contact.name, Decimal("0.00")) - amt
            )

    creditors: list[list[Any]] = [
        [name, bal] for name, bal in net_by_person.items() if bal > Decimal("0.00")
    ]
    debtors: list[list[Any]] = [
        [name, -bal] for name, bal in net_by_person.items() if bal < Decimal("0.00")
    ]

    transfers: list[SimplifiedTransfer] = []
    while creditors and debtors:
        creditors.sort(key=lambda item: (-item[1], item[0]))
        debtors.sort(key=lambda item: (-item[1], item[0]))

        cred = creditors[0]
        debt = debtors[0]
        settle_amt = min(cred[1], debt[1]).quantize(TWO_DP, rounding=ROUND_HALF_UP)

        if settle_amt > Decimal("0.00"):
            transfers.append(
                SimplifiedTransfer(
                    from_person=str(debt[0]),
                    to_person=str(cred[0]),
                    amount_inr=float(settle_amt),
                )
            )
        cred[1] = (cred[1] - settle_amt).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        debt[1] = (debt[1] - settle_amt).quantize(TWO_DP, rounding=ROUND_HALF_UP)

        if cred[1] <= Decimal("0.00"):
            creditors.pop(0)
        if debt[1] <= Decimal("0.00"):
            debtors.pop(0)

    return DebtSimplifyResponse(
        original_count=original_count,
        minimized_count=len(transfers),
        transfers=transfers,
    )


def build_upi_deep_link(
    db: Session,
    contact_id: int,
    amount_override: float | None = None,
    note_override: str | None = None,
) -> UPILinkResponse:
    contact = db.get(LedgerContact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Ledger contact not found")

    summary = compute_contact_summary(db, contact)
    net = summary.net_balance_inr
    amt = (
        float(_d(amount_override))
        if amount_override is not None and amount_override > 0
        else float(_d(abs(net)))
    )

    if net < 0:
        direction = "i_owe"
    elif net > 0:
        direction = "they_owe"
    else:
        direction = "settled"

    note = (note_override or f"Hostel IOU settlement with {contact.name}").strip()
    upi_uri: str | None = None
    if contact.upi_id and contact.upi_id.strip() and amt > 0:
        pa = quote(contact.upi_id.strip(), safe="@._-")
        pn = quote(contact.name.strip())
        tn = quote(note)
        upi_uri = f"upi://pay?pa={pa}&pn={pn}&am={amt:.2f}&tn={tn}&cu=INR"

    return UPILinkResponse(
        contact_id=contact.id,
        contact_name=contact.name,
        upi_id=contact.upi_id,
        amount_inr=amt,
        direction=direction,  # type: ignore[arg-type]
        note=note,
        upi_uri=upi_uri,
    )


def _render_receipt_png(
    contact_name: str,
    balance_label: str,
    lines: list[str],
    out_path: Path,
) -> None:
    """Render a crisp warm-editorial PNG receipt summary card into ./local_data/exports/."""
    width = 760
    line_height = 28
    height = max(360, 175 + len(lines) * line_height + 40)

    img = PILImage.new("RGB", (width, height), color=(250, 247, 242))  # #FAF7F2 warm paper
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    # Top brick-red editorial header bar (#B23A2E)
    draw.rectangle([(0, 0), (width, 82)], fill=(178, 58, 46))
    draw.text((28, 18), "DYNAMIC STUDENT OS — HOSTEL IOU RECEIPT", fill=(255, 255, 255), font=font)
    draw.text((28, 46), f"Contact: {contact_name}   |   {balance_label}", fill=(250, 240, 232), font=font)

    # Outer border
    draw.rectangle([(18, 98), (width - 18, height - 20)], outline=(215, 205, 190), width=2)

    y = 118
    for line in lines:
        draw.text((34, y), line[:96], fill=(31, 29, 26), font=font)
        y += line_height

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")


def generate_receipt_card(db: Session, contact_id: int) -> ReceiptCardResponse:
    contact = db.get(LedgerContact, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Ledger contact not found")

    summary = compute_contact_summary(db, contact)
    upi = build_upi_deep_link(db, contact_id)

    lines = [
        f"Hostel IOU Receipt — {contact.name} ({date.today().isoformat()})",
        f"Net Status: {summary.balance_label}",
        "-" * 54,
        "Itemized Entries:",
    ]
    if not summary.entries:
        lines.append("  (No IOU entries recorded)")
    else:
        for e in summary.entries[:18]:
            sign = "+" if e.direction == "they_owe" else "-"
            lines.append(
                f"  {e.entry_date.isoformat()} | {sign}Rs.{e.amount_inr:.2f} | [{e.category}] {e.note or ''}"
            )

    if summary.settlements:
        lines.append("-" * 54)
        lines.append("Settlements:")
        for s in summary.settlements[:10]:
            lbl = "I paid" if s.direction == "i_paid" else "They paid"
            lines.append(
                f"  {s.settlement_date.isoformat()} | {lbl} Rs.{s.amount_inr:.2f} via {s.method.upper()} {s.note or ''}"
            )

    lines.append("-" * 54)
    if upi.upi_uri:
        lines.append(f"UPI Pay Link: {upi.upi_uri}")

    itemized_text = "\n".join(lines)

    exports_dir = get_settings().exports_dir
    exports_dir.mkdir(parents=True, exist_ok=True)
    filename = f"receipt_{slugify(contact.name)}_{contact.id}.png"
    png_path = (exports_dir / filename).resolve()
    _render_receipt_png(contact.name, summary.balance_label, lines, png_path)

    return ReceiptCardResponse(
        contact_id=contact.id,
        contact_name=contact.name,
        net_balance_inr=summary.net_balance_inr,
        balance_label=summary.balance_label,
        upi_uri=upi.upi_uri,
        itemized_text=itemized_text,
        png_download_url=f"/api/ledger/receipt-card/{contact.id}/png",
        exported_png_filename=filename,
    )
