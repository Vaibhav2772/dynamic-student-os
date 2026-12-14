"""Agno AI Agent REST routes: Timetable Parser, Notice Quick-Drop, NL Rescheduler, and IOU Split Parser."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.agents.base import AgentUnavailableError
from app.agents.iou_parser_agent import parse_iou_with_agent
from app.agents.notice_override_agent import (
    apply_notice_overrides,
    parse_notice_with_agent,
)
from app.agents.rescheduler_agent import run_rescheduler_chat
from app.agents.timetable_parser_agent import (
    apply_parsed_timetable,
    parse_timetable_with_agent,
)
from app.config import get_settings
from app.database import get_db
from app.schemas.agents import (
    AgentStatusResponse,
    NoticeOverrideApplyRequest,
    RescheduleChatRequest,
    RescheduleChatResponse,
    TimetableApplyRequest,
)

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _raise_agent_http_error(exc: AgentUnavailableError) -> None:
    raise HTTPException(
        status_code=503,
        detail={
            "error_code": exc.code,
            "message": exc.message,
            "fallback_hint": exc.fallback_hint,
        },
    ) from exc


@router.get("/status", response_model=AgentStatusResponse)
def get_agents_status() -> AgentStatusResponse:
    settings = get_settings()
    return AgentStatusResponse(
        gemini_key_configured=bool(settings.google_api_key),
        primary_model=settings.gemini_model_id,
        fallback_models=settings.fallback_model_chain,
        agno_db_path=str(settings.agno_db_path),
    )


@router.post("/parse-timetable")
async def parse_timetable(
    raw_text: str = Form(default=""),
    file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    file_bytes: bytes | None = None
    filename: str | None = None
    mime_type: str | None = None

    if file is not None:
        file_bytes = await file.read()
        filename = file.filename
        mime_type = file.content_type

    if not raw_text.strip() and not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="Provide timetable text or upload a PDF/image/text file.",
        )

    try:
        proposal, model_used = parse_timetable_with_agent(
            raw_text=raw_text,
            file_bytes=file_bytes,
            filename=filename,
            mime_type=mime_type,
        )
    except AgentUnavailableError as exc:
        _raise_agent_http_error(exc)

    return {
        "model_used": model_used,
        "proposal": proposal.model_dump(mode="json"),
    }


@router.post("/apply-timetable")
def apply_timetable(
    payload: TimetableApplyRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return apply_parsed_timetable(db, payload)


@router.post("/parse-notice")
async def parse_notice(
    notice_text: str = Form(default=""),
    reference_date: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    image_bytes: bytes | None = None
    mime_type: str | None = None
    if image is not None:
        image_bytes = await image.read()
        mime_type = image.content_type

    if not notice_text.strip() and not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Paste notice/email text or attach a notice screenshot image.",
        )

    ref_d: date | None = None
    if reference_date and reference_date.strip():
        try:
            ref_d = date.fromisoformat(reference_date.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail="reference_date must be YYYY-MM-DD"
            ) from exc

    try:
        proposal, model_used = parse_notice_with_agent(
            db,
            notice_text=notice_text,
            image_bytes=image_bytes,
            mime_type=mime_type,
            reference_date=ref_d,
        )
    except AgentUnavailableError as exc:
        _raise_agent_http_error(exc)

    return {
        "model_used": model_used,
        "proposal": proposal.model_dump(mode="json"),
    }


@router.post("/apply-notice-overrides")
def confirm_and_apply_notice_overrides(
    payload: NoticeOverrideApplyRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return apply_notice_overrides(db, payload)


@router.post("/reschedule-chat", response_model=RescheduleChatResponse)
def reschedule_chat(
    payload: RescheduleChatRequest,
    db: Session = Depends(get_db),
) -> RescheduleChatResponse:
    try:
        return run_rescheduler_chat(db, payload)
    except AgentUnavailableError as exc:
        _raise_agent_http_error(exc)
        raise  # pragma: no cover


@router.post("/parse-iou")
async def parse_iou(
    raw_text: str = Form(default=""),
    reference_date: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    image_bytes: bytes | None = None
    mime_type: str | None = None
    if image is not None:
        image_bytes = await image.read()
        mime_type = image.content_type

    if not raw_text.strip() and not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Provide an expense description or upload a receipt image.",
        )

    ref_d: date | None = None
    if reference_date and reference_date.strip():
        try:
            ref_d = date.fromisoformat(reference_date.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail="reference_date must be YYYY-MM-DD"
            ) from exc

    try:
        proposal, model_used = parse_iou_with_agent(
            db,
            raw_text=raw_text,
            image_bytes=image_bytes,
            mime_type=mime_type,
            reference_date=ref_d,
        )
    except AgentUnavailableError as exc:
        _raise_agent_http_error(exc)

    return {
        "model_used": model_used,
        "proposal": proposal.model_dump(mode="json"),
    }
