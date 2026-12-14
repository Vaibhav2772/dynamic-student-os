"""n8n Outbound Webhook Client (with graceful no-op fallback) & Inbound Auth Guard."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import date, datetime, timezone
from typing import Any, Literal

import httpx
from fastapi import Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.routine import AcademicEvent
from app.models.timetable import Subject
from app.services.calendar_crunch_service import get_exam_crunch_alerts
from app.services.scheduler_service import get_day_routine

logger = logging.getLogger("student_os.n8n")

WebhookChannel = Literal[
    "exam_reminders",
    "morning_digest",
    "weekly_iou_digest",
    "hackathon_alert",
]


def _resolve_webhook_url(channel: WebhookChannel) -> str:
    s = get_settings()
    mapping = {
        "exam_reminders": s.n8n_webhook_exam_reminders_url,
        "morning_digest": s.n8n_webhook_morning_digest_url,
        "weekly_iou_digest": s.n8n_webhook_weekly_iou_digest_url,
        "hackathon_alert": s.n8n_webhook_hackathon_alert_url,
    }
    return (mapping.get(channel) or "").strip()


def sign_webhook_payload(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def dispatch_n8n_webhook(
    channel: WebhookChannel,
    event_name: str,
    payload: dict[str, Any],
    url_override: str | None = None,
    transport_override: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """
    Fire an outbound webhook to n8n.
    Gracefully degrades to a logged no-op if n8n is not configured or not running locally.
    """
    settings = get_settings()
    target_url = (url_override if url_override is not None else _resolve_webhook_url(channel)).strip()

    envelope = {
        "event": event_name,
        "channel": channel,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": payload,
    }

    if not target_url:
        return {
            "dispatched": False,
            "channel": channel,
            "event": event_name,
            "reason": "webhook_url_not_configured",
            "payload_preview": envelope,
        }

    raw_bytes = json.dumps(envelope, default=str).encode("utf-8")
    signature = sign_webhook_payload(raw_bytes, settings.n8n_ingest_api_key)
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": settings.n8n_ingest_api_key,
        "X-StudentOS-Signature": signature,
    }

    try:
        with httpx.Client(timeout=8.0, transport=transport_override) as client:
            resp = client.post(target_url, content=raw_bytes, headers=headers)
            return {
                "dispatched": 200 <= resp.status_code < 300,
                "status_code": resp.status_code,
                "channel": channel,
                "event": event_name,
            }
    except httpx.HTTPError as exc:
        logger.warning("n8n webhook (%s) unreachable: %s", channel, exc)
        return {
            "dispatched": False,
            "channel": channel,
            "event": event_name,
            "reason": f"n8n_unreachable: {type(exc).__name__}",
        }


def dispatch_escalating_exam_reminders(
    db: Session,
    ref_date: date | None = None,
    url_override: str | None = None,
    transport_override: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """
    Check upcoming exams/assignments for escalating 14-day, 7-day, and 48-hour reminder tiers.
    Updates `event.reminder_state` idempotently so each tier triggers at most once.
    """
    today = ref_date or date.today()
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    events = db.scalars(
        select(AcademicEvent).where(
            AcademicEvent.event_type.in_(["exam", "viva", "practical", "assignment"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.event_date >= today,
        )
    ).all()

    triggered: list[dict[str, Any]] = []
    for ev in events:
        days_left = (ev.event_date - today).days
        state = dict(
            ev.reminder_state
            or {"14d_sent": False, "7d_sent": False, "48h_sent": False}
        )

        tier_to_fire: str | None = None
        state_key: str | None = None
        if 0 <= days_left <= 2 and not state.get("48h_sent", False):
            tier_to_fire = "48_hours"
            state_key = "48h_sent"
        elif 3 <= days_left <= 7 and not state.get("7d_sent", False):
            tier_to_fire = "7_days"
            state_key = "7d_sent"
        elif 8 <= days_left <= 14 and not state.get("14d_sent", False):
            tier_to_fire = "14_days"
            state_key = "14d_sent"

        if tier_to_fire and state_key:
            sub = subs.get(ev.subject_id) if ev.subject_id else None
            item_payload = {
                "event_id": ev.id,
                "title": ev.title,
                "event_type": ev.event_type,
                "subject_code": sub.code if sub else None,
                "event_date": ev.event_date.isoformat(),
                "days_remaining": days_left,
                "reminder_tier": tier_to_fire,
            }
            hook_res = dispatch_n8n_webhook(
                channel="exam_reminders",
                event_name=f"exam.reminder.{tier_to_fire}",
                payload=item_payload,
                url_override=url_override,
                transport_override=transport_override,
            )
            state[state_key] = True
            ev.reminder_state = state
            triggered.append({**item_payload, "webhook_dispatched": hook_res["dispatched"]})

    db.commit()
    return {"checked_date": today.isoformat(), "triggered_count": len(triggered), "reminders": triggered}


def build_and_dispatch_morning_digest(
    db: Session,
    target_date: date | None = None,
    url_override: str | None = None,
    transport_override: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    day = target_date or date.today()
    routine = get_day_routine(db, day)
    crunch_alerts = get_exam_crunch_alerts(db, ref_date=day)
    from app.ml.engine import get_beat_ai_today

    beat_ai = get_beat_ai_today(db, day)

    digest = {
        "date": day.isoformat(),
        "day_name": routine.day_name,
        "day_weight": routine.day_weight,
        "recommended_wake_up_time": routine.recommended_wake_up_time.strftime("%H:%M"),
        "scheduled_class_hours": routine.scheduled_class_hours,
        "planned_study_hours": routine.planned_study_hours,
        "is_holiday": routine.is_holiday,
        "beat_ai_predicted_hours": beat_ai.predicted_study_hours,
        "beat_ai_headline": beat_ai.headline,
        "beat_ai_win_streak": beat_ai.win_streak,
        "crunch_alerts": [a.headline for a in crunch_alerts],
        "top_blocks": [
            {
                "time": f"{b.start_time.strftime('%H:%M')}–{b.end_time.strftime('%H:%M')}",
                "type": b.block_type,
                "title": b.title,
            }
            for b in routine.blocks
        ],
    }

    hook_res = dispatch_n8n_webhook(
        channel="morning_digest",
        event_name="routine.morning_digest",
        payload=digest,
        url_override=url_override,
        transport_override=transport_override,
    )
    return {"digest": digest, "webhook": hook_res}


def verify_n8n_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> bool:
    """FastAPI dependency guarding inbound n8n webhook endpoints (e.g. /api/hackathons/ingest)."""
    expected = get_settings().n8n_ingest_api_key
    if not x_api_key or not hmac.compare_digest(x_api_key.strip(), expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")
    return True
