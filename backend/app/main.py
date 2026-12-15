"""Dynamic Student OS — FastAPI Application Entrypoint."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, init_db
from app.models.routine import AcademicEvent
from app.routers import (
    agents,
    attendance,
    calendar,
    hackathons,
    integrations,
    ledger,
    ml,
    profile,
    routine,
    subjects,
    timetable,
    vault,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    settings.ensure_local_dirs()
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Dynamic Student OS API",
        version="0.1.0",
        description="Local-first academic core, adaptive routine, ML habit engine, hostel IOU ledger, and hackathon radar.",
        lifespan=lifespan,
    )

    raw_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        *[o.strip().rstrip("/") for o in settings.frontend_origin.split(",") if o.strip()],
    ]
    allowed_origins = list(dict.fromkeys(raw_origins))

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_origin_regex=r"^https://.*\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(profile.router)
    app.include_router(timetable.router)
    app.include_router(routine.router)
    app.include_router(calendar.router)
    app.include_router(subjects.router)
    app.include_router(vault.router)
    app.include_router(attendance.router)
    app.include_router(agents.router)
    app.include_router(ml.router)
    app.include_router(ledger.router)
    app.include_router(hackathons.router)
    app.include_router(integrations.router)

    @app.get("/api/health", tags=["system"])
    def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
        journal_mode = "unknown"
        if settings.database_url.startswith("sqlite"):
            row = db.execute(text("PRAGMA journal_mode;")).fetchone()
            if row:
                journal_mode = str(row[0])

        upcoming_events = db.scalars(
            select(AcademicEvent)
            .where(AcademicEvent.event_date >= date.today())
            .order_by(AcademicEvent.event_date.asc())
            .limit(5)
        ).all()

        return {
            "status": "ok",
            "phase": 5,
            "local_data_dir": str(settings.local_data_dir),
            "vault_dir_exists": settings.vault_dir.is_dir(),
            "sqlite_journal_mode": journal_mode,
            "gemini_key_configured": bool(settings.google_api_key),
            "gemini_model_id": settings.gemini_model_id,
            "gemini_fallback_models": settings.fallback_model_chain,
            "upcoming_events_preview": [
                {
                    "id": ev.id,
                    "title": ev.title,
                    "event_type": ev.event_type,
                    "event_date": ev.event_date.isoformat(),
                }
                for ev in upcoming_events
            ],
        }

    return app


app = create_app()
