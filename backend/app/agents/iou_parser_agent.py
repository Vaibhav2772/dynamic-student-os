"""Contact-Aware Hostel IOU & Receipt Split Parser Agno Agent."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from agno.media import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import RunnerOverride, run_agent_with_fallback
from app.models.ledger import LedgerContact
from app.schemas.agents import ProposedIOUSplitItem, SplitProposal


def _round_inr(val: float) -> float:
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _build_contact_lookup(contacts: list[LedgerContact]) -> tuple[dict[str, int], dict[int, str]]:
    alias_to_id: dict[str, int] = {}
    id_to_name: dict[int, str] = {}
    for c in contacts:
        id_to_name[c.id] = c.name
        alias_to_id[c.name.strip().lower()] = c.id
        # Also allow first-name matching only if unambiguous (handled by setdefault)
        first_token = c.name.strip().lower().split(" ")[0]
        if first_token and first_token not in alias_to_id:
            alias_to_id[first_token] = c.id
        if c.nickname and c.nickname.strip():
            alias_to_id[c.nickname.strip().lower()] = c.id
    return alias_to_id, id_to_name


def _postprocess_split_proposal(
    proposal: SplitProposal,
    contacts: list[LedgerContact],
    ref_date: date,
) -> SplitProposal:
    """Resolve existing LedgerContact IDs cleanly and validate split arithmetic via Decimal."""
    alias_to_id, id_to_name = _build_contact_lookup(contacts)
    warnings = list(proposal.arithmetic_warnings)
    total_dec = Decimal(str(proposal.total_amount_inr)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    clean_splits: list[ProposedIOUSplitItem] = []
    splits_sum_dec = Decimal("0.00")

    for item in proposal.splits:
        matched_id = item.matched_contact_id
        if matched_id is not None and matched_id not in id_to_name:
            matched_id = None
        if matched_id is None:
            key = item.contact_name.strip().lower()
            matched_id = alias_to_id.get(key)

        amt_dec = Decimal(str(item.amount_inr)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        splits_sum_dec += amt_dec
        canonical_name = id_to_name[matched_id] if matched_id in id_to_name else item.contact_name.strip()

        clean_splits.append(
            item.model_copy(
                update={
                    "contact_name": canonical_name,
                    "matched_contact_id": matched_id,
                    "amount_inr": float(amt_dec),
                }
            )
        )

    if not clean_splits:
        warnings.append("No friend split entries were detected; confirm participant names manually.")
    elif splits_sum_dec > total_dec + Decimal("0.05"):
        warnings.append(
            f"Split entries sum to ₹{splits_sum_dec} which exceeds total ₹{total_dec}."
        )

    return SplitProposal(
        total_amount_inr=_round_inr(float(total_dec)),
        paid_by=proposal.paid_by,
        category=proposal.category,
        entry_date=proposal.entry_date or ref_date.isoformat(),
        note=proposal.note.strip(),
        splits=clean_splits,
        summary=proposal.summary
        or f"Parsed ₹{float(total_dec):.2f} across {len(clean_splits)} contact(s).",
        arithmetic_warnings=warnings,
    )


def parse_iou_with_agent(
    db: Session,
    *,
    raw_text: str = "",
    image_bytes: bytes | None = None,
    mime_type: str | None = None,
    reference_date: date | None = None,
    runner_override: RunnerOverride | None = None,
) -> tuple[SplitProposal, str]:
    """
    Parse natural-language hostel expenses or uploaded receipt images into a validated SplitProposal.
    Injects existing `ledger_contacts` (names + nicknames) into prompt context to prevent duplicates.
    """
    ref_date = reference_date or date.today()
    contacts = db.scalars(select(LedgerContact).order_by(LedgerContact.name.asc())).all()

    contacts_block = (
        "\n".join(
            f"- id={c.id} | name=\"{c.name}\" | nickname=\"{c.nickname or ''}\" | upi=\"{c.upi_id or ''}\""
            for c in contacts
        )
        if contacts
        else "- (no saved contacts yet)"
    )

    images: list[Image] | None = None
    if image_bytes:
        img_mime = (mime_type or "image/png").strip().lower()
        if not img_mime.startswith("image/"):
            img_mime = "image/png"
        images = [Image(content=image_bytes, mime_type=img_mime)]

    prompt = (
        f"Reference Date (today): {ref_date.isoformat()}\n\n"
        "Existing Hostel Ledger Contacts (reuse matched_contact_id & canonical name whenever a name or nickname matches!):\n"
        f"{contacts_block}\n\n"
        "--- EXPENSE DESCRIPTION OR RECEIPT ---\n"
        f"{raw_text.strip() if raw_text.strip() else '(See attached receipt image.)'}\n\n"
        "Return a SplitProposal with direction='they_owe' when I paid for friends, or direction='i_owe' when a friend paid for me. "
        "Do NOT include 'me' as a contact in splits (only include the other people)."
    )

    raw_proposal, model_used = run_agent_with_fallback(
        name="IOUParserAgent",
        description="Parses natural-language hostel IOU descriptions and receipt images into contact-matched SplitProposals.",
        instructions=[
            "You extract structured Indian hostel expenses (INR) into SplitProposal.",
            "Always match mentions/nicknames against Existing Hostel Ledger Contacts and populate matched_contact_id to avoid creating duplicate contacts.",
            "When 'Paid X split between me, A, and B' is stated, divide X equally by total participants (including me), and emit split entries ONLY for A and B with direction='they_owe'.",
            "When someone else paid (e.g. 'Kabir paid 300 for auto, split between me and Kabir'), emit direction='i_owe' for my share owed to Kabir.",
        ],
        prompt=prompt,
        output_schema=SplitProposal,
        images=images,
        runner_override=runner_override,
    )
    sanitized = _postprocess_split_proposal(raw_proposal, list(contacts), ref_date)
    return sanitized, model_used
