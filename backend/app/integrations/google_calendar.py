"""Google Calendar OAuth2 Integration pushing events to a dedicated 'Student OS' sub-calendar."""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.hackathon import Hackathon
from app.models.routine import AcademicEvent
from app.models.timetable import Subject
from app.services.timetable_service import get_or_create_profile

logger = logging.getLogger("student_os.gcal")

GCAL_SCOPES = ["https://www.googleapis.com/auth/calendar"]
DEFAULT_TIMEZONE = "Asia/Kolkata"


def _client_secrets_path():
    s = get_settings()
    return s.resolve_repo_path(s.google_oauth_client_secrets_raw)


def _token_file_path():
    s = get_settings()
    return s.resolve_repo_path(s.google_oauth_token_raw)


def load_valid_credentials() -> Credentials | None:
    token_path = _token_file_path()
    if not token_path.is_file():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(token_path), GCAL_SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json(), encoding="utf-8")
        if creds and creds.valid:
            return creds
    except Exception as exc:
        logger.warning("Failed to load/refresh Google OAuth token: %s", exc)
    return None


def get_google_calendar_status(db: Session) -> dict[str, Any]:
    settings = get_settings()
    profile = get_or_create_profile(db)
    secrets_ok = _client_secrets_path().is_file()
    creds = load_valid_credentials()
    return {
        "client_secret_configured": secrets_ok,
        "client_secret_path": str(_client_secrets_path()),
        "connected": creds is not None,
        "calendar_name": settings.google_calendar_name,
        "google_calendar_id": profile.google_calendar_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
    }


def generate_google_auth_url() -> dict[str, Any]:
    secrets_path = _client_secrets_path()
    settings = get_settings()
    if not secrets_path.is_file():
        return {
            "configured": False,
            "auth_url": None,
            "message": (
                f"Google OAuth client secret file not found at {secrets_path}. "
                "Download OAuth 2.0 Client JSON from Google Cloud Console and place it there to enable 1-click sync."
            ),
        }

    flow = Flow.from_client_secrets_file(
        str(secrets_path),
        scopes=GCAL_SCOPES,
        redirect_uri=settings.google_oauth_redirect_uri,
    )
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return {"configured": True, "auth_url": auth_url, "state": state}


def ensure_student_os_subcalendar(service: Any, db: Session) -> str:
    """Locate or create the dedicated 'Student OS' sub-calendar on the user's Google account."""
    settings = get_settings()
    profile = get_or_create_profile(db)
    target_summary = settings.google_calendar_name

    if profile.google_calendar_id:
        try:
            existing = service.calendars().get(calendarId=profile.google_calendar_id).execute()
            if existing and existing.get("id"):
                return str(existing["id"])
        except Exception:
            pass

    cal_list = service.calendarList().list().execute()
    for entry in cal_list.get("items", []):
        if entry.get("summary") == target_summary:
            cal_id = str(entry["id"])
            profile.google_calendar_id = cal_id
            db.commit()
            return cal_id

    created = (
        service.calendars()
        .insert(
            body={
                "summary": target_summary,
                "description": "Automated exams, holidays, assignments, and hackathons from Dynamic Student OS.",
                "timeZone": DEFAULT_TIMEZONE,
            }
        )
        .execute()
    )
    cal_id = str(created["id"])
    profile.google_calendar_id = cal_id
    db.commit()
    return cal_id


def complete_google_oauth_callback(db: Session, code: str) -> dict[str, Any]:
    secrets_path = _client_secrets_path()
    settings = get_settings()
    if not secrets_path.is_file():
        return {"connected": False, "error": "OAuth client secrets file missing"}

    flow = Flow.from_client_secrets_file(
        str(secrets_path),
        scopes=GCAL_SCOPES,
        redirect_uri=settings.google_oauth_redirect_uri,
    )
    flow.fetch_token(code=code)
    creds = flow.credentials

    token_path = _token_file_path()
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")

    service = build("calendar", "v3", credentials=creds)
    cal_id = ensure_student_os_subcalendar(service, db)
    return {
        "connected": True,
        "google_calendar_id": cal_id,
        "calendar_name": settings.google_calendar_name,
    }


def build_gcal_event_body(
    event: AcademicEvent, subject_code: str | None = None
) -> dict[str, Any]:
    prefix = f"[{event.event_type.upper()}]"
    sub_tag = f" {subject_code} —" if subject_code else ""
    summary = f"{prefix}{sub_tag} {event.title}"

    body: dict[str, Any] = {
        "summary": summary,
        "description": event.description or f"Synced from Dynamic Student OS ({event.event_type}).",
    }

    if event.start_time is not None:
        end_t = event.end_time or time(min(23, event.start_time.hour + 1), event.start_time.minute)
        end_d = event.end_date or event.event_date
        start_dt = datetime.combine(event.event_date, event.start_time)
        end_dt = datetime.combine(end_d, end_t)
        if end_dt <= start_dt:
            end_dt = start_dt + timedelta(hours=1)
        body["start"] = {"dateTime": start_dt.isoformat(), "timeZone": DEFAULT_TIMEZONE}
        body["end"] = {"dateTime": end_dt.isoformat(), "timeZone": DEFAULT_TIMEZONE}
    else:
        # Google Calendar all-day end.date is exclusive
        exclusive_end = (event.end_date or event.event_date) + timedelta(days=1)
        body["start"] = {"date": event.event_date.isoformat()}
        body["end"] = {"date": exclusive_end.isoformat()}

    if event.event_type in ("exam", "viva", "practical", "assignment"):
        body["reminders"] = {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 48 * 60},
                {"method": "popup", "minutes": 7 * 24 * 60},
            ],
        }
    return body


def upsert_academic_event_to_gcal(
    db: Session,
    event: AcademicEvent,
    service_override: Any | None = None,
) -> dict[str, Any]:
    service = service_override
    if service is None:
        creds = load_valid_credentials()
        if creds is None:
            return {"synced": False, "reason": "google_calendar_not_connected"}
        service = build("calendar", "v3", credentials=creds)

    try:
        cal_id = ensure_student_os_subcalendar(service, db)
        sub = db.get(Subject, event.subject_id) if event.subject_id else None
        payload = build_gcal_event_body(event, subject_code=sub.code if sub else None)

        if event.google_calendar_event_id:
            resp = (
                service.events()
                .update(
                    calendarId=cal_id,
                    eventId=event.google_calendar_event_id,
                    body=payload,
                )
                .execute()
            )
        else:
            resp = service.events().insert(calendarId=cal_id, body=payload).execute()
            event.google_calendar_event_id = str(resp["id"])
            db.commit()

        return {
            "synced": True,
            "calendar_id": cal_id,
            "google_calendar_event_id": event.google_calendar_event_id,
        }
    except Exception as exc:
        logger.warning("Google Calendar event upsert failed: %s", exc)
        return {"synced": False, "reason": str(exc)}


def sync_all_events_to_gcal(
    db: Session, service_override: Any | None = None
) -> dict[str, Any]:
    service = service_override
    if service is None:
        creds = load_valid_credentials()
        if creds is None:
            return {
                "synced": False,
                "synced_count": 0,
                "reason": "google_calendar_not_connected",
            }
        service = build("calendar", "v3", credentials=creds)

    cal_id = ensure_student_os_subcalendar(service, db)
    events = db.scalars(
        select(AcademicEvent).where(AcademicEvent.is_completed.is_(False))
    ).all()
    synced_count = 0
    for ev in events:
        res = upsert_academic_event_to_gcal(db, ev, service_override=service)
        if res.get("synced"):
            synced_count += 1

    # Also push registered hackathons
    reg_hackathons = db.scalars(
        select(Hackathon).where(Hackathon.user_status == "registered")
    ).all()
    for hk in reg_hackathons:
        body = {
            "summary": f"[HACKATHON] {hk.title}",
            "description": f"{hk.url}\nMode: {hk.mode}",
            "start": {"date": hk.start_date.isoformat()},
            "end": {"date": (hk.end_date + timedelta(days=1)).isoformat()},
        }
        try:
            if hk.google_calendar_event_id:
                service.events().update(
                    calendarId=cal_id, eventId=hk.google_calendar_event_id, body=body
                ).execute()
            else:
                created = service.events().insert(calendarId=cal_id, body=body).execute()
                hk.google_calendar_event_id = str(created["id"])
            synced_count += 1
        except Exception as exc:
            logger.warning("Failed to sync hackathon %s to GCal: %s", hk.id, exc)

    db.commit()
    return {"synced": True, "calendar_id": cal_id, "synced_count": synced_count}
