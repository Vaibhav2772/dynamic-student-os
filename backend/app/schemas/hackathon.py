"""Pydantic v2 schemas for Domain & Location-Aware Hackathon Radar."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HackathonIngestItem(BaseModel):
    external_id: str | None = Field(default=None, max_length=128)
    title: str = Field(..., min_length=2, max_length=255)
    source_platform: str = Field(default="devfolio", max_length=64)
    url: str = Field(..., min_length=4, max_length=1024)
    description: str = ""
    themes: list[str] = Field(default_factory=list)
    mode: Literal["online", "offline", "hybrid"] = "online"
    city: str | None = None
    lat: float | None = None
    lng: float | None = None
    registration_deadline: datetime | None = None
    start_date: date
    end_date: date


class HackathonIngestBatch(BaseModel):
    hackathons: list[HackathonIngestItem] = Field(..., min_length=1)


class HackathonExtractProposal(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    source_platform: str = Field(default="other", max_length=64)
    url: str = Field(default="https://example.com/hackathon", max_length=1024)
    description: str = ""
    themes: list[str] = Field(default_factory=list)
    mode: Literal["online", "offline", "hybrid"] = "online"
    city: str | None = None
    lat: float | None = None
    lng: float | None = None
    registration_deadline: str | None = Field(
        default=None, description="ISO datetime YYYY-MM-DDTHH:MM:SS if known"
    )
    start_date: str = Field(..., description="ISO date YYYY-MM-DD")
    end_date: str = Field(..., description="ISO date YYYY-MM-DD")
    summary: str = ""


class HackathonParseUrlRequest(BaseModel):
    url_or_text: str = Field(..., min_length=4, max_length=6000)
    fetch_url_metadata: bool = True
    auto_save: bool = False


class HackathonActionRequest(BaseModel):
    action: Literal["interested", "registered", "ignored", "new"]


class HackathonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_id: str
    title: str
    source_platform: str
    url: str
    description: str
    themes: list[str]
    mode: str
    city: str | None
    lat: float | None
    lng: float | None
    distance_km: float | None
    within_travel_radius: bool = True
    registration_deadline: datetime | None
    hours_to_deadline: float | None = None
    deadline_urgent_48h: bool = False
    start_date: date
    end_date: date
    domain_match_score: float
    clash_status: str
    clash_details: str | None
    user_status: str
    google_calendar_event_id: str | None


class HackathonActionResponse(BaseModel):
    hackathon: HackathonRead
    prep_block_created: bool = False
    prep_block_summary: str | None = None
    negative_weights_updated: dict[str, float] = Field(default_factory=dict)
    gcal_synced: bool = False
    n8n_dispatched: bool = False
