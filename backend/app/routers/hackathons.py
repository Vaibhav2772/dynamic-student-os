"""Hackathon Radar Routes: List/Filter, n8n Authenticated Ingest, Agno URL Parser, and Actions."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.agents.base import AgentUnavailableError
from app.agents.hackathon_parser_agent import parse_hackathon_url_or_text
from app.database import get_db
from app.integrations.n8n_client import verify_n8n_api_key
from app.schemas.hackathon import (
    HackathonActionRequest,
    HackathonActionResponse,
    HackathonIngestBatch,
    HackathonIngestItem,
    HackathonParseUrlRequest,
    HackathonRead,
)
from app.services.hackathon_service import (
    apply_hackathon_action,
    list_scored_hackathons,
    seed_sample_hackathons,
    upsert_ingested_hackathons,
)

router = APIRouter(prefix="/api/hackathons", tags=["hackathons"])


@router.get("", response_model=list[HackathonRead])
def get_hackathons(
    auto_seed: bool = Query(default=True),
    mode: str | None = Query(default=None),
    clash_status: str | None = Query(default=None),
    include_ignored: bool = Query(default=False),
    within_radius_only: bool = Query(default=False),
    min_match_score: float = Query(default=0.0, ge=0.0, le=100.0),
    db: Session = Depends(get_db),
) -> list[HackathonRead]:
    return list_scored_hackathons(
        db,
        auto_seed=auto_seed,
        mode=mode,
        clash_status=clash_status,
        include_ignored=include_ignored,
        within_radius_only=within_radius_only,
        min_match_score=min_match_score,
    )


@router.post("/seed-samples", response_model=list[HackathonRead])
def seed_samples(
    reset: bool = Query(default=False), db: Session = Depends(get_db)
) -> list[HackathonRead]:
    return seed_sample_hackathons(db, reset=reset)


@router.post("/ingest", status_code=201)
def ingest_hackathons_from_n8n(
    payload: HackathonIngestBatch,
    _authorized: bool = Depends(verify_n8n_api_key),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    saved = upsert_ingested_hackathons(db, payload.hackathons)
    return {
        "ingested_count": len(saved),
        "hackathons": [h.model_dump(mode="json") for h in saved],
    }


@router.post("/parse-url")
def parse_hackathon_url(
    payload: HackathonParseUrlRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        proposal, model_used = parse_hackathon_url_or_text(
            url_or_text=payload.url_or_text,
            fetch_url_metadata=payload.fetch_url_metadata,
        )
    except AgentUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error_code": exc.code,
                "message": exc.message,
                "fallback_hint": exc.fallback_hint,
            },
        ) from exc

    saved_hackathon: dict[str, Any] | None = None
    if payload.auto_save:
        try:
            s_date = date.fromisoformat(proposal.start_date.strip())
            e_date = date.fromisoformat(proposal.end_date.strip())
            if e_date < s_date:
                e_date = s_date
        except ValueError:
            s_date = date.today()
            e_date = date.today()

        reg_dl: datetime | None = None
        if proposal.registration_deadline:
            try:
                reg_dl = datetime.fromisoformat(proposal.registration_deadline.replace("Z", "+00:00"))
            except ValueError:
                reg_dl = None

        ingested = upsert_ingested_hackathons(
            db,
            [
                HackathonIngestItem(
                    title=proposal.title,
                    source_platform=proposal.source_platform,
                    url=proposal.url,
                    description=proposal.description,
                    themes=proposal.themes,
                    mode=proposal.mode,
                    city=proposal.city,
                    lat=proposal.lat,
                    lng=proposal.lng,
                    registration_deadline=reg_dl,
                    start_date=s_date,
                    end_date=e_date,
                )
            ],
        )
        saved_hackathon = ingested[0].model_dump(mode="json") if ingested else None

    return {
        "model_used": model_used,
        "proposal": proposal.model_dump(mode="json"),
        "saved_hackathon": saved_hackathon,
    }


@router.post("/{hackathon_id}/action", response_model=HackathonActionResponse)
def perform_hackathon_action(
    hackathon_id: int,
    payload: HackathonActionRequest,
    db: Session = Depends(get_db),
) -> HackathonActionResponse:
    return apply_hackathon_action(db, hackathon_id=hackathon_id, action=payload.action)
