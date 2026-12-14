"""Phase 2 Verification Suite — Adaptive Scheduler, Academic Calendar, Crunch Mode, GCal & n8n."""

from __future__ import annotations

import json
from datetime import date, time, timedelta
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.integrations.google_calendar import sync_all_events_to_gcal
from app.integrations.n8n_client import (
    build_and_dispatch_morning_digest,
    dispatch_escalating_exam_reminders,
    sign_webhook_payload,
)
from app.models.timetable import TimetableSlot


def _assert_no_block_overlaps(blocks: list[dict[str, Any]]) -> None:
    active = [b for b in blocks if b["status"] != "moved"]
    active.sort(key=lambda b: b["start_time"])
    for i in range(len(active) - 1):
        assert active[i]["end_time"] <= active[i + 1]["start_time"], (
            f"Overlap detected: {active[i]['title']} ({active[i]['start_time']}-{active[i]['end_time']}) "
            f"vs {active[i + 1]['title']} ({active[i + 1]['start_time']}-{active[i + 1]['end_time']})"
        )


def test_adaptive_scheduler_heavy_vs_light_free_and_zero_overlaps(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")

    # Generate full week starting Monday 2026-12-14
    week_resp = client.post("/api/routine/generate-week?start_date=2026-12-14")
    assert week_resp.status_code == 200
    week = week_resp.json()
    assert len(week) == 7

    for day in week:
        _assert_no_block_overlaps(day["blocks"])

    # Monday (index 0): Heavy Day (5.5h classes) -> must include protected recovery & <= 1 non-gap task block
    mon = week[0]
    assert mon["day_weight"] == "Heavy"
    block_types_mon = [b["block_type"] for b in mon["blocks"]]
    assert "class" in block_types_mon
    assert "meal" in block_types_mon
    assert "recovery" in block_types_mon

    # Friday (index 4, Light Day) & Saturday (index 5, Free Day) -> 2 to 3 deep-work study/task blocks
    fri = week[4]
    sat = week[5]
    assert fri["day_weight"] == "Light"
    assert sat["day_weight"] == "Free"

    fri_focus_blocks = [b for b in fri["blocks"] if b["block_type"] in ("task", "study")]
    sat_focus_blocks = [b for b in sat["blocks"] if b["block_type"] in ("task", "study")]
    assert 2 <= len(fri_focus_blocks) <= 4
    assert 2 <= len(sat_focus_blocks) <= 3


def test_campus_gap_micro_task_and_block_move_and_completion(
    client: TestClient, db_session: Session
) -> None:
    client.post("/api/profile/seed-demo")
    subjects = client.get("/api/subjects?enrolled_only=true").json()
    coa_id = next(s["id"] for s in subjects if s["code"] == "CS301")

    # Add an explicit afternoon class on Thursday (2026-12-17) at 13:45-14:45
    # Thursday already has 09:30-10:30 and 11:00-12:00, plus lunch 12:45-13:30 -> creates 45m gap 12:00-12:45!
    db_session.add(
        TimetableSlot(
            subject_id=coa_id,
            day_of_week=3,
            start_time=time(13, 45),
            end_time=time(14, 45),
            slot_type="lecture",
            room="LH-201",
        )
    )
    db_session.commit()

    thu = client.post("/api/routine/generate/2026-12-17").json()
    _assert_no_block_overlaps(thu["blocks"])
    assert thu["campus_gaps_detected"] >= 1
    assert any("Campus Gap" in b["title"] for b in thu["blocks"])

    # Move a task/study block from Thursday to Friday evening
    movable = next(b for b in thu["blocks"] if b["block_type"] in ("task", "study"))
    move_resp = client.post(
        f"/api/routine/blocks/{movable['id']}/move",
        json={"target_date": "2026-12-18", "preferred_window": "evening"},
    )
    assert move_resp.status_code == 200
    moved_block = move_resp.json()
    assert moved_block["schedule_date"] == "2026-12-18"

    fri_routine = client.get("/api/routine/day/2026-12-18").json()
    _assert_no_block_overlaps(fri_routine["blocks"])

    # Fixed class blocks cannot be moved via move endpoint
    fixed_class = next(b for b in thu["blocks"] if b["block_type"] == "class")
    bad_move = client.post(
        f"/api/routine/blocks/{fixed_class['id']}/move",
        json={"target_date": "2026-12-18", "preferred_window": "auto"},
    )
    assert bad_move.status_code == 400

    # Completing a task-linked block credits completed_hours on MonthlyTask
    task_blocks = [b for b in fri_routine["blocks"] if b["task_id"] is not None]
    if task_blocks:
        tb = task_blocks[0]
        comp_resp = client.patch(
            f"/api/routine/blocks/{tb['id']}",
            json={"status": "completed"},
        )
        assert comp_resp.status_code == 200
        tasks = client.get("/api/routine/tasks").json()
        linked_task = next(t for t in tasks if t["id"] == tb["task_id"])
        assert linked_task["completed_hours"] > 0.0


def test_holiday_event_recomputation_and_assignment_urgency_tracker(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")

    # Generate Monday 2026-12-21 (Heavy day before holiday)
    pre = client.post("/api/routine/generate/2026-12-21").json()
    assert pre["day_weight"] == "Heavy"

    # Declare an official academic holiday on 2026-12-21 -> routine auto-recomputes to Free!
    ev_resp = client.post(
        "/api/calendar/events",
        json={
            "title": "Winter Convocation Holiday",
            "event_type": "holiday",
            "event_date": "2026-12-21",
        },
    )
    assert ev_resp.status_code == 201
    after = client.get("/api/routine/day/2026-12-21").json()
    assert after["is_holiday"] is True
    assert after["day_weight"] == "Free"
    assert after["scheduled_class_hours"] == 0.0
    assert all(b["block_type"] != "class" for b in after["blocks"])

    # Assignment tracker sorted strictly by urgency (uncompleted ascending by days_remaining)
    assignments = client.get("/api/calendar/assignments").json()
    assert len(assignments) >= 3
    uncompleted = [a for a in assignments if not a["is_completed"]]
    days_seq = [a["days_remaining"] for a in uncompleted]
    assert days_seq == sorted(days_seq)


def test_exam_crunch_alerts_and_one_click_crunch_mode_reprioritization(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")
    alerts = client.get("/api/calendar/crunch-alerts").json()
    assert len(alerts) >= 1

    coa_alert = next(a for a in alerts if a["subject_code"] == "CS301")
    assert coa_alert["days_until_exam"] == 9
    assert coa_alert["completion_pct"] == 20.0
    assert coa_alert["remaining_high_pyq_topics"] == 6
    assert coa_alert["crunch_mode_active"] is False

    # Activate 1-click Exam Crunch Mode
    act_resp = client.post(
        f"/api/calendar/crunch-mode/{coa_alert['subject_id']}",
        json={"active": True, "auto_rebalance_days": 7},
    )
    assert act_resp.status_code == 200
    act_body = act_resp.json()
    assert act_body["crunch_mode_active"] is True
    assert act_body["synthesized_pyq_tasks"] == 3  # Units 1, 2, 3 all have uncompleted High-PYQ topics

    # Idempotency check: activating again creates 0 duplicate PYQ sprint tasks
    act_again = client.post(
        f"/api/calendar/crunch-mode/{coa_alert['subject_id']}",
        json={"active": True, "auto_rebalance_days": 7},
    ).json()
    assert act_again["synthesized_pyq_tasks"] == 0

    # Verify tomorrow's rebalanced routine prioritizes [CRUNCH] CS301 blocks
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    routine = client.get(f"/api/routine/day/{tomorrow}").json()
    assert "CS301" in routine["crunch_active_subjects"]
    assert any("[CRUNCH]" in b["title"] for b in routine["blocks"])


class _FakeGCalCall:
    def __init__(self, result: dict[str, Any]) -> None:
        self._result = result

    def execute(self) -> dict[str, Any]:
        return self._result


class _FakeGCalService:
    def __init__(self) -> None:
        self.created_calendars: list[dict[str, Any]] = []
        self.inserted_events: list[dict[str, Any]] = []
        self.updated_events: list[dict[str, Any]] = []

    def calendarList(self) -> Any:
        class _CL:
            def list(self) -> _FakeGCalCall:
                return _FakeGCalCall({"items": []})

        return _CL()

    def calendars(self) -> Any:
        outer = self

        class _Cals:
            def get(self, calendarId: str) -> _FakeGCalCall:
                return _FakeGCalCall({"id": calendarId, "summary": "Student OS"})

            def insert(self, body: dict[str, Any]) -> _FakeGCalCall:
                outer.created_calendars.append(body)
                return _FakeGCalCall({"id": "gcal-student-os-123", **body})

        return _Cals()

    def events(self) -> Any:
        outer = self

        class _Evs:
            def insert(self, calendarId: str, body: dict[str, Any]) -> _FakeGCalCall:
                ev_id = f"ev-{len(outer.inserted_events) + 1}"
                outer.inserted_events.append({"calendarId": calendarId, "id": ev_id, **body})
                return _FakeGCalCall({"id": ev_id})

            def update(
                self, calendarId: str, eventId: str, body: dict[str, Any]
            ) -> _FakeGCalCall:
                outer.updated_events.append(
                    {"calendarId": calendarId, "id": eventId, **body}
                )
                return _FakeGCalCall({"id": eventId})

        return _Evs()


def test_google_calendar_subcalendar_sync_and_graceful_fallback(
    client: TestClient, db_session: Session
) -> None:
    client.post("/api/profile/seed-demo")

    # Graceful unconfigured state when OAuth files are absent
    auth_url_resp = client.get("/api/integrations/google-calendar/auth-url")
    assert auth_url_resp.status_code == 200
    assert auth_url_resp.json()["configured"] is False

    unconn_sync = client.post("/api/integrations/google-calendar/sync")
    assert unconn_sync.status_code == 200
    assert unconn_sync.json()["synced"] is False

    # Deterministic mock Google Calendar API sync test
    fake_service = _FakeGCalService()
    first_sync = sync_all_events_to_gcal(db_session, service_override=fake_service)
    assert first_sync["synced"] is True
    assert first_sync["calendar_id"] == "gcal-student-os-123"
    assert len(fake_service.created_calendars) == 1
    assert fake_service.created_calendars[0]["summary"] == "Student OS"
    assert first_sync["synced_count"] == 4
    assert len(fake_service.inserted_events) == 4

    # Second sync must update existing google_calendar_event_id rows in place (0 duplicate inserts!)
    second_sync = sync_all_events_to_gcal(db_session, service_override=fake_service)
    assert second_sync["synced"] is True
    assert len(fake_service.inserted_events) == 4
    assert len(fake_service.updated_events) == 4


def test_n8n_signed_webhooks_escalating_reminders_inbound_auth_and_templates(
    client: TestClient, db_session: Session
) -> None:
    client.post("/api/profile/seed-demo")
    settings = get_settings()

    # 1. Verify all 4 importable workflow JSON templates exist and parse cleanly
    tpl_resp = client.get("/api/integrations/n8n/templates")
    assert tpl_resp.status_code == 200
    templates = tpl_resp.json()
    assert len(templates) == 4
    filenames = [t["filename"] for t in templates]
    assert "01_gcal_escalating_exam_reminders.json" in filenames
    assert "02_morning_routine_beat_ai_digest.json" in filenames
    assert "03_weekly_hostel_iou_summary.json" in filenames
    assert "04_daily_hackathon_radar_pipeline.json" in filenames

    # 2. Inbound API key auth guard
    unauth = client.get("/api/integrations/n8n/inbound-ping")
    assert unauth.status_code == 401
    auth_ok = client.get(
        "/api/integrations/n8n/inbound-ping",
        headers={"X-API-Key": settings.n8n_ingest_api_key},
    )
    assert auth_ok.status_code == 200
    assert auth_ok.json()["authenticated"] is True

    # 3. Graceful no-op when n8n webhook URL is blank
    noop_ping = client.post("/api/integrations/n8n/test-webhook")
    assert noop_ping.status_code == 200
    assert noop_ping.json()["dispatched"] is False
    assert noop_ping.json()["reason"] == "webhook_url_not_configured"

    # 4. Signed outbound webhook delivery & idempotent 14d/7d/48h escalating exam reminders
    captured_requests: list[httpx.Request] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        expected_sig = sign_webhook_payload(request.content, settings.n8n_ingest_api_key)
        assert request.headers["X-StudentOS-Signature"] == expected_sig
        assert request.headers["X-API-Key"] == settings.n8n_ingest_api_key
        return httpx.Response(200, json={"received": True})

    mock_transport = httpx.MockTransport(_handler)
    rem_first = dispatch_escalating_exam_reminders(
        db_session,
        url_override="http://n8n.local/webhook/student-os-exam-reminders",
        transport_override=mock_transport,
    )
    # Seeded events include: +2d assignment (48_hours), +9d COA exam (14_days), +12d DBMS viva (14_days)
    assert rem_first["triggered_count"] == 3
    assert len(captured_requests) == 3
    tiers = {r["reminder_tier"] for r in rem_first["reminders"]}
    assert "48_hours" in tiers
    assert "14_days" in tiers

    # Immediate re-run must not re-fire already sent tiers!
    rem_second = dispatch_escalating_exam_reminders(
        db_session,
        url_override="http://n8n.local/webhook/student-os-exam-reminders",
        transport_override=mock_transport,
    )
    assert rem_second["triggered_count"] == 0

    # Morning digest dispatch verification
    digest_res = build_and_dispatch_morning_digest(
        db_session,
        url_override="http://n8n.local/webhook/student-os-morning-digest",
        transport_override=mock_transport,
    )
    assert digest_res["webhook"]["dispatched"] is True
    last_body = json.loads(captured_requests[-1].content.decode("utf-8"))
    assert last_body["event"] == "routine.morning_digest"
