"""Phase 3 Verification Suite — Agno AI Agents (Mocked + Live-Flag Gated)."""

from __future__ import annotations

import io
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents import base as agent_base
from app.agents.iou_parser_agent import parse_iou_with_agent
from app.agents.notice_override_agent import parse_notice_with_agent
from app.agents.rescheduler_agent import run_rescheduler_chat
from app.agents.timetable_parser_agent import parse_timetable_with_agent
from app.config import get_settings
from app.models.ledger import LedgerContact
from app.schemas.agents import (
    NoticeOverrideProposal,
    ParsedSubjectItem,
    ParsedTimetableSlot,
    ProposedIOUSplitItem,
    ProposedScheduleOverride,
    RescheduleChatRequest,
    SplitProposal,
    TimetableParseProposal,
)


def _clear_gemini_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    # Also ensure Settings doesn't re-read real key from root .env file during this test
    orig_settings = get_settings()
    monkeypatch.setattr(orig_settings, "google_api_key_raw", "")
    monkeypatch.setattr(orig_settings, "gemini_api_key_raw", "")


def _ensure_fake_gemini_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-fake-key-for-mocked-agents")
    get_settings.cache_clear()


def test_missing_google_api_key_returns_clean_503_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_gemini_keys(monkeypatch)

    # Deterministic routes remain 100% healthy
    health = client.get("/api/health")
    assert health.status_code == 200
    status = client.get("/api/agents/status")
    assert status.status_code == 200
    assert status.json()["gemini_key_configured"] is False

    # All 4 AI endpoints fail gracefully with structured 503 JSON
    tt_resp = client.post("/api/agents/parse-timetable", data={"raw_text": "Mon 9-10 CS301"})
    assert tt_resp.status_code == 503
    assert tt_resp.json()["detail"]["error_code"] == "GEMINI_API_KEY_MISSING"

    nt_resp = client.post("/api/agents/parse-notice", data={"notice_text": "Tomorrow holiday"})
    assert nt_resp.status_code == 503
    assert nt_resp.json()["detail"]["error_code"] == "GEMINI_API_KEY_MISSING"

    rc_resp = client.post("/api/agents/reschedule-chat", json={"message": "Move COA to Friday"})
    assert rc_resp.status_code == 503
    assert rc_resp.json()["detail"]["error_code"] == "GEMINI_API_KEY_MISSING"

    iou_resp = client.post("/api/agents/parse-iou", data={"raw_text": "Paid 420 biryani"})
    assert iou_resp.status_code == 503
    assert iou_resp.json()["detail"]["error_code"] == "GEMINI_API_KEY_MISSING"


def test_model_fallback_chain_recovers_on_primary_error(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_fake_gemini_key(monkeypatch)
    monkeypatch.setenv("GEMINI_MODEL_ID", "primary-model-x")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL_ID", "fallback-model-y")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "fallback-model-y,fallback-model-z")
    get_settings.cache_clear()

    tried_models: list[str] = []

    def _mock_runner(
        model_id: str,
        _prompt: str,
        _images: Any,
        _files: Any,
        _tools: Any,
        _session_id: str | None,
    ) -> Any:
        tried_models.append(model_id)
        if model_id == "primary-model-x":
            raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit reached")
        return NoticeOverrideProposal(
            overrides=[],
            summary="Recovered cleanly on fallback model",
        )

    result, used_model = agent_base.run_agent_with_fallback(
        name="FallbackTestAgent",
        description="Tests fallback",
        instructions="test",
        prompt="test",
        output_schema=NoticeOverrideProposal,
        runner_override=_mock_runner,
    )
    assert tried_models == ["primary-model-x", "fallback-model-y"]
    assert used_model == "fallback-model-y"
    assert isinstance(result, NoticeOverrideProposal)
    assert result.summary == "Recovered cleanly on fallback model"


def test_timetable_parser_pdf_and_apply_deterministic(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_fake_gemini_key(monkeypatch)
    captured: dict[str, Any] = {}

    def _mock_runner(
        model_id: str,
        prompt: str,
        images: Any,
        files: Any,
        _tools: Any,
        _session_id: str | None,
    ) -> TimetableParseProposal:
        captured["model_id"] = model_id
        captured["prompt"] = prompt
        captured["files"] = files
        captured["images"] = images
        return TimetableParseProposal(
            subjects=[
                ParsedSubjectItem(code="cs401", name="Distributed Systems", credits=4.0),
                ParsedSubjectItem(
                    code="cs452", name="Quantum Computing", credits=3.0, is_elective=True
                ),
            ],
            slots=[
                ParsedTimetableSlot(
                    subject_code="cs401",
                    day_of_week=0,
                    start_time="9:00",
                    end_time="10:00",
                    slot_type="lecture",
                    room="LH-101",
                ),
                # Invalid reversed slot must be dropped deterministically with warning
                ParsedTimetableSlot(
                    subject_code="cs401",
                    day_of_week=1,
                    start_time="14:00",
                    end_time="13:00",
                    slot_type="lecture",
                ),
                ParsedTimetableSlot(
                    subject_code="cs452",
                    day_of_week=2,
                    start_time="11:00",
                    end_time="12:00",
                    slot_type="lecture",
                    room="LH-202",
                ),
            ],
        )

    fake_pdf = b"%PDF-1.4\n%fake timetable pdf bytes\n"
    proposal, model_used = parse_timetable_with_agent(
        raw_text="CS401 Mon 9-10 LH-101",
        file_bytes=fake_pdf,
        filename="dept_timetable.pdf",
        mime_type="application/pdf",
        runner_override=_mock_runner,
    )
    assert model_used == get_settings().gemini_model_id
    assert captured["files"] is not None and len(captured["files"]) == 1
    assert captured["files"][0].filename == "dept_timetable.pdf"
    assert len(proposal.slots) == 2
    assert proposal.slots[0].subject_code == "CS401"
    assert proposal.slots[0].start_time == "09:00"
    assert len(proposal.warnings) == 1

    # Apply parsed timetable via REST endpoint selecting only CS401 as enrolled
    apply_resp = client.post(
        "/api/agents/apply-timetable",
        json={
            "subjects": [s.model_dump() for s in proposal.subjects],
            "slots": [sl.model_dump() for sl in proposal.slots],
            "enrolled_subject_codes": ["CS401"],
            "enrolled_lab_batch": "B1",
            "replace_existing_slots": True,
        },
    )
    assert apply_resp.status_code == 200
    body = apply_resp.json()
    assert body["created_subjects"] == 2
    assert body["created_slots"] == 2

    # Unenrolled CS452 must be filtered out on Wednesday day timetable
    wed = client.get("/api/timetable/day/2026-12-16").json()
    assert all(s["subject_code"] != "CS452" for s in wed["slots"])


def test_notice_quick_drop_parser_and_apply_recomputes_schedule(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_fake_gemini_key(monkeypatch)
    client.post("/api/profile/seed-demo")

    mon_before = client.get("/api/timetable/day/2026-12-14").json()
    assert mon_before["wake_up"]["recommended_wake_up_time"] == "08:15:00"
    first_slot_id = mon_before["slots"][0]["slot_id"]
    captured_prompt: dict[str, str] = {}

    def _mock_runner(
        _model_id: str,
        prompt: str,
        images: Any,
        _files: Any,
        _tools: Any,
        _session_id: str | None,
    ) -> NoticeOverrideProposal:
        captured_prompt["text"] = prompt
        captured_prompt["has_image"] = str(bool(images))
        return NoticeOverrideProposal(
            overrides=[
                ProposedScheduleOverride(
                    override_date="2026-12-14",
                    subject_code="CS301",
                    slot_id=first_slot_id,
                    action="cancel",
                    reason="Faculty attending workshop",
                )
            ],
            summary="Cancelled Monday 09:00 CS301 lecture.",
        )

    proposal, _ = parse_notice_with_agent(
        db_session,
        notice_text="Guys, tomorrow's COA 9am lecture is cancelled.",
        image_bytes=b"\x89PNG\r\n\x1a\nfake",
        mime_type="image/png",
        reference_date=date(2026, 12, 13),
        runner_override=_mock_runner,
    )
    assert "CS301" in captured_prompt["text"]
    assert f"slot_id={first_slot_id}" in captured_prompt["text"]
    assert captured_prompt["has_image"] == "True"
    assert len(proposal.overrides) == 1

    # Confirm & apply via REST endpoint -> Monday wake-up shifts to 09:00:00 and routine updates
    apply_resp = client.post(
        "/api/agents/apply-notice-overrides",
        json={
            "overrides": [o.model_dump() for o in proposal.overrides],
            "source_notice_text": "Guys, tomorrow's COA 9am lecture is cancelled.",
        },
    )
    assert apply_resp.status_code == 200
    assert apply_resp.json()["applied_count"] == 1
    assert apply_resp.json()["affected_dates"] == ["2026-12-14"]

    mon_after = client.get("/api/timetable/day/2026-12-14").json()
    assert mon_after["wake_up"]["recommended_wake_up_time"] == "09:00:00"
    assert mon_after["active_class_hours"] == 4.5


def test_rescheduler_agent_executes_deterministic_tools_and_updates_db(
    client: TestClient,
    db_session: Session,
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ensure_fake_gemini_key(monkeypatch)
    client.post("/api/profile/seed-demo")

    # Pre-generate Monday (2026-12-14) and Friday (2026-12-18)
    client.post("/api/routine/generate/2026-12-14")
    client.post("/api/routine/generate/2026-12-18")

    def _mock_tool_runner(
        _model_id: str,
        _prompt: str,
        _images: Any,
        _files: Any,
        tools: Any,
        session_id: str | None,
    ) -> str:
        assert session_id == "test-session-1"
        tool_map = {fn.__name__: fn for fn in tools}

        # 1. Inspect Monday schedule
        mon_json = json.loads(tool_map["get_day_schedule"]("2026-12-14"))
        movable = [b for b in mon_json["blocks"] if b["movable"] and b["type"] != "recovery"]
        assert len(movable) >= 1
        target_block_id = movable[0]["block_id"]

        # 2. Move the task block deterministically to Friday evening
        move_res = json.loads(tool_map["move_task_block"](target_block_id, "2026-12-18", "evening"))
        assert move_res["moved"] is True
        return f"Moved block {target_block_id} to Friday ({move_res['start']}-{move_res['end']})."

    res = run_rescheduler_chat(
        db_session,
        RescheduleChatRequest(
            message="I'm drained after Monday's lab, move my task block to Friday evening",
            reference_date=date(2026, 12, 14),
            session_id="test-session-1",
        ),
        runner_override=_mock_tool_runner,
    )
    assert [a.tool_name for a in res.actions_executed] == ["get_day_schedule", "move_task_block"]
    assert "2026-12-14" in res.affected_dates
    assert "2026-12-18" in res.affected_dates
    assert "Moved block" in res.reply
    assert (isolated_env / "agno_sessions_test.db").parent.is_dir()

    # Confirm the block moved cleanly with zero overlap on Friday
    fri = client.get("/api/routine/day/2026-12-18").json()
    active_fri = sorted(
        [b for b in fri["blocks"] if b["status"] != "moved"],
        key=lambda x: x["start_time"],
    )
    for i in range(len(active_fri) - 1):
        assert active_fri[i]["end_time"] <= active_fri[i + 1]["start_time"]


def test_iou_parser_injects_existing_contacts_and_resolves_nicknames(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_fake_gemini_key(monkeypatch)
    kabir = LedgerContact(name="Kabir Verma", nickname="Kabs", upi_id="kabir@okaxis")
    dev = LedgerContact(name="Dev Patel", nickname="Dev", upi_id="dev@okicici")
    db_session.add_all([kabir, dev])
    db_session.commit()
    db_session.refresh(kabir)
    db_session.refresh(dev)

    captured: dict[str, Any] = {}

    def _mock_iou_runner(
        _model_id: str,
        prompt: str,
        images: Any,
        _files: Any,
        _tools: Any,
        _session_id: str | None,
    ) -> SplitProposal:
        captured["prompt"] = prompt
        captured["images"] = images
        # Intentionally leave matched_contact_id=None on Kabs to verify deterministic nickname matching
        return SplitProposal(
            total_amount_inr=420.0,
            paid_by="me",
            category="food",
            note="Biryani split",
            splits=[
                ProposedIOUSplitItem(contact_name="Kabs", amount_inr=140.0, direction="they_owe"),
                ProposedIOUSplitItem(
                    contact_name="Dev Patel",
                    matched_contact_id=dev.id,
                    amount_inr=140.0,
                    direction="they_owe",
                ),
            ],
        )

    proposal, _ = parse_iou_with_agent(
        db_session,
        raw_text="Paid 420 for biryani, split between me, Kabs, and Dev",
        image_bytes=b"\x89PNG\r\n\x1a\nreceipt",
        mime_type="image/png",
        reference_date=date(2026, 12, 14),
        runner_override=_mock_iou_runner,
    )
    # Prompt MUST contain existing ledger contact names & nicknames
    assert "Kabir Verma" in captured["prompt"]
    assert "Kabs" in captured["prompt"]
    assert "Dev Patel" in captured["prompt"]
    assert captured["images"] is not None and len(captured["images"]) == 1

    # Post-processing resolves Kabs -> Kabir Verma DB ID cleanly
    assert proposal.splits[0].matched_contact_id == kabir.id
    assert proposal.splits[0].contact_name == "Kabir Verma"
    assert proposal.splits[1].matched_contact_id == dev.id
    assert proposal.arithmetic_warnings == []


@pytest.mark.live
def test_live_gemini_iou_parser(db_session: Session) -> None:
    if os.getenv("RUN_LIVE_LLM_TESTS") != "1" or not get_settings().google_api_key:
        pytest.skip("Set RUN_LIVE_LLM_TESTS=1 and GOOGLE_API_KEY to run live Agno test.")

    db_session.add(LedgerContact(name="Kabir Verma", nickname="Kabs"))
    db_session.add(LedgerContact(name="Dev Patel", nickname="Dev"))
    db_session.commit()

    proposal, model_used = parse_iou_with_agent(
        db_session,
        raw_text="Paid 420 for biryani, split equally between me, Kabir, and Dev",
    )
    assert model_used
    assert proposal.total_amount_inr == 420.0
    assert len(proposal.splits) == 2
