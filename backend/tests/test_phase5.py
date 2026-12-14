"""Phase 5 Verification Suite — Hostel IOU Ledger, Debt Simplifier, UPI/PNG Receipts & Hackathon Radar."""

from __future__ import annotations

from datetime import date, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.hackathon_parser_agent import parse_hackathon_url_or_text
from app.config import get_settings
from app.models.routine import AcademicEvent, DailyScheduleBlock
from app.schemas.hackathon import HackathonExtractProposal
from app.services.hackathon_service import evaluate_academic_clash, haversine_km


def test_hostel_ledger_balances_offset_anti_double_count_and_offline_sync(
    client: TestClient,
) -> None:
    c_resp = client.post(
        "/api/ledger/contacts",
        json={"name": "Arjun Rao", "nickname": "Arj", "upi_id": "arjun.rao@okhdfcbank"},
    )
    assert c_resp.status_code == 201
    arjun_id = c_resp.json()["id"]

    # 1. Log 1-on-1 entries: they owe 250, I owe 100 -> net +150.00
    r1 = client.post(
        "/api/ledger/entries",
        json={
            "contact_id": arjun_id,
            "amount_inr": 250.0,
            "direction": "they_owe",
            "category": "food",
            "note": "Canteen snacks",
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/ledger/entries",
        json={
            "contact_id": arjun_id,
            "amount_inr": 100.0,
            "direction": "i_owe",
            "category": "printouts",
            "note": "Lab manual print",
        },
    )
    assert r2.status_code == 201

    # 2. Record an offset settlement of ₹50 (they_paid) -> net MUST drop from 150 to exact 100 (zero double-counting!)
    s_resp = client.post(
        "/api/ledger/settlements",
        json={
            "contact_id": arjun_id,
            "amount_inr": 50.0,
            "direction": "they_paid",
            "method": "offset",
            "note": "Offset against auto share",
        },
    )
    assert s_resp.status_code == 201

    summary = client.get("/api/ledger/summary").json()
    arjun_sum = next(c for c in summary["contacts"] if c["contact"]["id"] == arjun_id)
    assert arjun_sum["net_balance_inr"] == 100.0

    # 3. Group split creates shared group_split_id across participants
    split_resp = client.post(
        "/api/ledger/group-split",
        json={
            "category": "food",
            "note": "Hostel pizza",
            "splits": [
                {"contact_id": arjun_id, "amount_inr": 150.0, "direction": "they_owe"},
                {"contact_name": "Siddharth", "amount_inr": 150.0, "direction": "they_owe"},
            ],
        },
    )
    assert split_resp.status_code == 201
    assert split_resp.json()["entries_created"] == 2
    assert split_resp.json()["group_split_id"].startswith("split-")

    # 4. Offline PWA batch sync idempotency via client_offline_id
    offline_batch = [
        {
            "contact_id": arjun_id,
            "amount_inr": 60.0,
            "direction": "they_owe",
            "category": "transport",
            "note": "Offline e-rickshaw log",
            "client_offline_id": "offline-iou-uuid-001",
        }
    ]
    sync1 = client.post("/api/ledger/entries/batch-sync", json=offline_batch)
    sync2 = client.post("/api/ledger/entries/batch-sync", json=offline_batch)
    assert sync1.status_code == 200
    assert sync2.status_code == 200
    assert sync1.json()["entries"][0]["id"] == sync2.json()["entries"][0]["id"]

    # Net for Arjun: 100 + 150 + 60 = 310.00 (not 370!)
    summary_after = client.get("/api/ledger/summary").json()
    arjun_after = next(c for c in summary_after["contacts"] if c["contact"]["id"] == arjun_id)
    assert arjun_after["net_balance_inr"] == 310.0


def test_debt_simplifier_recurring_bills_upi_link_and_png_receipt(
    client: TestClient, isolated_env: Path
) -> None:
    # 1. Greedy Debt Simplification: A->B 200, B->C 200, A->C 100 reduces to single transfer A->C 300!
    simp = client.post(
        "/api/ledger/simplify",
        json={
            "debts": [
                {"from_person": "Aarav", "to_person": "Kabir", "amount_inr": 200.0},
                {"from_person": "Kabir", "to_person": "Dev", "amount_inr": 200.0},
                {"from_person": "Aarav", "to_person": "Dev", "amount_inr": 100.0},
            ]
        },
    )
    assert simp.status_code == 200
    body = simp.json()
    assert body["original_count"] == 3
    assert body["minimized_count"] == 1
    assert body["transfers"] == [
        {"from_person": "Aarav", "to_person": "Dev", "amount_inr": 300.0}
    ]

    # 2. Recurring Hostel Split idempotency
    c_resp = client.post(
        "/api/ledger/contacts",
        json={"name": "Rohan Nair", "upi_id": "rohan@oksbi"},
    )
    rohan_id = c_resp.json()["id"]
    client.post(
        "/api/ledger/entries",
        json={
            "contact_id": rohan_id,
            "amount_inr": 350.0,
            "direction": "i_owe",
            "category": "utilities",
            "note": "Hostel Wi-Fi",
            "entry_date": "2026-12-05",
            "is_recurring": True,
            "recurrence_day": 5,
        },
    )
    rec1 = client.post("/api/ledger/recurring/process?ref_date=2027-01-10").json()
    assert rec1["generated_count"] == 1
    rec2 = client.post("/api/ledger/recurring/process?ref_date=2027-01-15").json()
    assert rec2["generated_count"] == 0

    # 3. UPI Deep Link format
    upi = client.get(f"/api/ledger/upi-link/{rohan_id}").json()
    assert upi["direction"] == "i_owe"
    assert upi["amount_inr"] == 700.0
    assert upi["upi_uri"].startswith("upi://pay?pa=rohan@oksbi&pn=Rohan%20Nair&am=700.00&tn=")
    assert upi["upi_uri"].endswith("&cu=INR")

    # 4. Receipt Card text + downloadable PNG generated in exports/
    card = client.get(f"/api/ledger/receipt-card/{rohan_id}").json()
    assert "Rohan Nair" in card["itemized_text"]
    assert (isolated_env / "exports" / card["exported_png_filename"]).is_file()

    png_resp = client.get(f"/api/ledger/receipt-card/{rohan_id}/png")
    assert png_resp.status_code == 200
    assert png_resp.headers["content-type"] == "image/png"
    assert png_resp.content[:4] == b"\x89PNG"


def test_hackathon_3_layer_pipeline_haversine_complete_clash_partition(
    client: TestClient, db_session: Session
) -> None:
    client.post("/api/profile/seed-demo")

    # 1. Exact Haversine distance verification (Bengaluru to Mumbai ~845 km; Bengaluru to Koramangala ~5 km)
    d_mumbai = haversine_km(12.9716, 77.5946, 19.0760, 72.8777)
    d_local = haversine_km(12.9716, 77.5946, 12.9352, 77.6245)
    assert 820.0 <= d_mumbai <= 870.0
    assert 3.0 <= d_local <= 8.0

    # 2. Complete Layer-3 Academic Clash partition (Red / Yellow / Green)
    # Create a dedicated exam on Saturday 2027-02-20
    exam_day = date(2027, 2, 20)
    db_session.add(
        AcademicEvent(
            title="Synthetic End-Sem Exam",
            event_type="exam",
            event_date=exam_day,
            start_time=time(9, 30),
            end_time=time(12, 30),
        )
    )
    db_session.commit()

    # Direct exam overlap -> RED
    st_direct, _ = evaluate_academic_clash(db_session, date(2027, 2, 19), date(2027, 2, 21))
    assert st_direct == "red"

    # Free weekend ending 2 days before exam -> RED (0–3 day critical window!)
    st_2d, _ = evaluate_academic_clash(db_session, date(2027, 2, 17), date(2027, 2, 18))
    assert st_2d == "red"

    # Free weekend (Sat Feb 13 - Sun Feb 14) ending 6 days before exam (Feb 20) -> YELLOW (4–7 day window!)
    st_6d, details_6d = evaluate_academic_clash(db_session, date(2027, 2, 13), date(2027, 2, 14))
    assert st_6d == "yellow"
    assert "4–7 days" in details_6d

    # Weekday (Mon Feb 01 - Tue Feb 02) overlapping enrolled lectures -> YELLOW with safe-skip notes
    st_wk, details_wk = evaluate_academic_clash(db_session, date(2027, 2, 1), date(2027, 2, 2))
    assert st_wk == "yellow"
    assert "Overlaps classes" in details_wk

    # Free weekend (Sat Feb 06 - Sun Feb 07) with no exam within 7 days -> GREEN
    st_free, _ = evaluate_academic_clash(db_session, date(2027, 2, 6), date(2027, 2, 7))
    assert st_free == "green"

    # 3. Verify sample hackathons auto-seed & radius filter works cleanly
    all_hks = client.get("/api/hackathons").json()
    assert len(all_hks) >= 7
    assert any(h["deadline_urgent_48h"] for h in all_hks)
    assert any(not h["within_travel_radius"] for h in all_hks)  # Mumbai offline hack > 50km

    nearby_only = client.get("/api/hackathons?within_radius_only=true").json()
    assert all(h["within_travel_radius"] for h in nearby_only)
    assert len(nearby_only) < len(all_hks)


def test_hackathon_n8n_ingest_url_parser_im_in_and_not_relevant_loops(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post("/api/profile/seed-demo")
    settings = get_settings()

    # 1. Authenticated n8n ingest endpoint
    ingest_payload = {
        "hackathons": [
            {
                "external_id": "n8n-ingest-test-01",
                "title": "AI Compilers & Local Agents Hack",
                "source_platform": "devfolio",
                "url": "https://devfolio.co/hackathons/ai-compilers",
                "description": "Build fast AI agents and systems compilers.",
                "themes": ["AI/ML", "Systems"],
                "mode": "online",
                "start_date": (date.today() + timedelta(days=30)).isoformat(),
                "end_date": (date.today() + timedelta(days=31)).isoformat(),
            }
        ]
    }
    unauth = client.post("/api/hackathons/ingest", json=ingest_payload)
    assert unauth.status_code == 401

    ok_ingest = client.post(
        "/api/hackathons/ingest",
        json=ingest_payload,
        headers={"X-API-Key": settings.n8n_ingest_api_key},
    )
    assert ok_ingest.status_code == 201
    ingested_hk = ok_ingest.json()["hackathons"][0]
    hk_id = ingested_hk["id"]

    # 2. "I'm In" (registered) creates a conflict-free `hackathon_prep` block in daily routine!
    reg_resp = client.post(
        f"/api/hackathons/{hk_id}/action",
        json={"action": "registered"},
    )
    assert reg_resp.status_code == 200
    assert reg_resp.json()["prep_block_created"] is True
    prep_blk = db_session.scalars(
        select(DailyScheduleBlock).where(
            DailyScheduleBlock.hackathon_id == hk_id,
            DailyScheduleBlock.block_type == "hackathon_prep",
        )
    ).first()
    assert prep_blk is not None

    # 3. "Not Relevant" (ignored) records negative theme weights & down-ranks similar hackathons!
    all_before = client.get("/api/hackathons?include_ignored=true").json()
    web3_hacks = [h for h in all_before if "Web3" in h["themes"]]
    assert len(web3_hacks) >= 2
    first_web3, second_web3 = web3_hacks[0], web3_hacks[1]
    score_second_before = second_web3["domain_match_score"]

    ign_resp = client.post(
        f"/api/hackathons/{first_web3['id']}/action",
        json={"action": "ignored"},
    )
    assert ign_resp.status_code == 200
    assert ign_resp.json()["negative_weights_updated"].get("web3", 0.0) >= 1.0

    all_after = client.get("/api/hackathons?include_ignored=true").json()
    second_after = next(h for h in all_after if h["id"] == second_web3["id"])
    assert second_after["domain_match_score"] <= score_second_before

    # 4. Mocked Agno URL Parser Agent verification
    monkeypatch.setenv("GOOGLE_API_KEY", "test-fake-key-for-mocked-agents")
    get_settings.cache_clear()

    def _mock_hk_runner(
        _model_id: str,
        _prompt: str,
        _images: Any,
        _files: Any,
        _tools: Any,
        _session_id: str | None,
    ) -> HackathonExtractProposal:
        return HackathonExtractProposal(
            title="Parsed Campus Systems Hack",
            source_platform="devfolio",
            url="https://devfolio.co/hackathons/parsed-systems",
            description="Systems & AI marathon",
            themes=["Systems", "AI/ML"],
            mode="online",
            start_date="2027-03-06",
            end_date="2027-03-07",
        )

    prop, _model = parse_hackathon_url_or_text(
        url_or_text="https://devfolio.co/hackathons/parsed-systems",
        fetch_url_metadata=False,
        runner_override=_mock_hk_runner,
    )
    assert prop.title == "Parsed Campus Systems Hack"
    assert prop.mode == "online"

    # 5. UTC-aware registration deadline normalizes accurately to local wall-clock hours
    from datetime import datetime, timezone

    dl_utc = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat().replace("+00:00", "Z")
    tz_resp = client.post(
        "/api/hackathons/ingest",
        json={
            "hackathons": [
                {
                    "external_id": "n8n-utc-deadline-check",
                    "title": "UTC Deadline Check Hack",
                    "source_platform": "devfolio",
                    "url": "https://devfolio.co/hackathons/utc-check",
                    "description": "Tests UTC to local deadline conversion.",
                    "themes": ["AI/ML"],
                    "mode": "online",
                    "registration_deadline": dl_utc,
                    "start_date": (date.today() + timedelta(days=25)).isoformat(),
                    "end_date": (date.today() + timedelta(days=26)).isoformat(),
                }
            ]
        },
        headers={"X-API-Key": settings.n8n_ingest_api_key},
    )
    assert tz_resp.status_code == 201
    tz_hk = tz_resp.json()["hackathons"][0]
    assert tz_hk["deadline_urgent_48h"] is True
    assert 22.5 <= tz_hk["hours_to_deadline"] <= 25.5
