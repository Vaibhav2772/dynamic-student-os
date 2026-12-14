"""Google Calendar OAuth2 & n8n Automation Integration Routes."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import REPO_ROOT, get_settings
from app.database import get_db
from app.integrations.google_calendar import (
    complete_google_oauth_callback,
    generate_google_auth_url,
    get_google_calendar_status,
    sync_all_events_to_gcal,
)
from app.integrations.n8n_client import (
    build_and_dispatch_morning_digest,
    dispatch_escalating_exam_reminders,
    dispatch_n8n_webhook,
    verify_n8n_api_key,
)

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


@router.get("/status")
def integrations_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    s = get_settings()
    gcal = get_google_calendar_status(db)
    workflows_dir = REPO_ROOT / "n8n_workflows"
    workflow_files = (
        sorted(p.name for p in workflows_dir.glob("*.json"))
        if workflows_dir.is_dir()
        else []
    )

    return {
        "google_calendar": gcal,
        "n8n": {
            "exam_reminders_configured": bool(s.n8n_webhook_exam_reminders_url.strip()),
            "morning_digest_configured": bool(s.n8n_webhook_morning_digest_url.strip()),
            "weekly_iou_configured": bool(s.n8n_webhook_weekly_iou_digest_url.strip()),
            "hackathon_alert_configured": bool(s.n8n_webhook_hackathon_alert_url.strip()),
            "workflow_templates": workflow_files,
        },
    }


@router.get("/google-calendar/auth-url")
def google_calendar_auth_url() -> dict[str, Any]:
    return generate_google_auth_url()


@router.get("/google-calendar/callback")
def google_calendar_oauth_callback(
    code: str = Query(...),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return complete_google_oauth_callback(db, code=code)


@router.post("/google-calendar/sync")
def google_calendar_sync_all(db: Session = Depends(get_db)) -> dict[str, Any]:
    return sync_all_events_to_gcal(db)


@router.post("/n8n/dispatch-exam-reminders")
def trigger_exam_reminders(
    ref_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return dispatch_escalating_exam_reminders(db, ref_date=ref_date)


@router.post("/n8n/morning-digest")
def trigger_morning_digest(
    target_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_and_dispatch_morning_digest(db, target_date=target_date)


@router.post("/n8n/test-webhook")
def test_outbound_webhook() -> dict[str, Any]:
    return dispatch_n8n_webhook(
        channel="morning_digest",
        event_name="system.ping",
        payload={"message": "Dynamic Student OS webhook connectivity check"},
    )


@router.get("/n8n/inbound-ping")
def verify_inbound_n8n_auth(
    _authorized: bool = Depends(verify_n8n_api_key),
) -> dict[str, Any]:
    return {"authenticated": True, "service": "Dynamic Student OS"}


@router.get("/n8n/templates")
def list_n8n_templates() -> list[dict[str, Any]]:
    workflows_dir = REPO_ROOT / "n8n_workflows"
    if not workflows_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for fpath in sorted(workflows_dir.glob("*.json")):
        try:
            parsed = json.loads(fpath.read_text(encoding="utf-8"))
            out.append(
                {
                    "filename": fpath.name,
                    "name": parsed.get("name", fpath.stem),
                    "nodes_count": len(parsed.get("nodes", [])),
                    "tags": parsed.get("tags", []),
                    "workflow": parsed,
                }
            )
        except Exception:
            continue
    return out
