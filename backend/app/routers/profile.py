"""Profile, Onboarding, Demo Seeding, and JSON Template Import/Export Routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.profile import UserProfileRead, UserProfileUpdate
from app.services.seed_demo_service import (
    export_semester_json,
    import_semester_json,
    seed_cs_demo_semester,
)
from app.services.timetable_service import get_or_create_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=UserProfileRead)
def read_profile(db: Session = Depends(get_db)) -> UserProfileRead:
    profile = get_or_create_profile(db)
    return UserProfileRead.model_validate(profile)


@router.put("", response_model=UserProfileRead)
def update_profile(
    payload: UserProfileUpdate, db: Session = Depends(get_db)
) -> UserProfileRead:
    profile = get_or_create_profile(db)
    data = payload.model_dump(exclude_unset=True)

    if data.pop("clear_sleep_anchor_cap", False):
        profile.sleep_anchor_cap_time = None
        data.pop("sleep_anchor_cap_time", None)

    if "mess_meal_windows" in data and data["mess_meal_windows"] is not None:
        profile.mess_meal_windows = [w.model_dump() for w in payload.mess_meal_windows or []]
        data.pop("mess_meal_windows", None)

    if "enabled_dashboard_modules" in data and data["enabled_dashboard_modules"] is not None:
        merged = dict(profile.enabled_dashboard_modules or {})
        merged.update(data.pop("enabled_dashboard_modules"))
        profile.enabled_dashboard_modules = merged

    for field, value in data.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    return UserProfileRead.model_validate(profile)


@router.post("/seed-demo")
def seed_demo(
    reset: bool = Query(default=False), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return seed_cs_demo_semester(db, reset=reset)


@router.get("/export-json")
def export_template(db: Session = Depends(get_db)) -> dict[str, Any]:
    return export_semester_json(db)


@router.post("/import-json")
def import_template(
    payload: dict[str, Any] = Body(...),
    replace: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return import_semester_json(db, payload=payload, replace=replace)
