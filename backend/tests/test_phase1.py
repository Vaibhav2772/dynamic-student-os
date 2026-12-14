"""Phase 1 Verification Suite — Foundation & Academic Core."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.subject_hub import AttendanceLog, StudyMaterial
from app.services.attendance_sgpa_service import compute_attendance_math
from app.services.subject_vault_service import resolve_jailed_vault_path


def test_health_and_local_data_wal_bootstrap(client: TestClient, isolated_env: Path) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["sqlite_journal_mode"].lower() == "wal"
    assert body["vault_dir_exists"] is True
    assert (isolated_env / "vault").is_dir()
    assert (isolated_env / "ml_models").is_dir()
    assert (isolated_env / "exports").is_dir()


def test_demo_seeder_and_json_export_import_roundtrip(
    client: TestClient, isolated_env: Path
) -> None:
    seed_resp = client.post("/api/profile/seed-demo")
    assert seed_resp.status_code == 200
    assert seed_resp.json()["seeded"] is True
    assert seed_resp.json()["subjects_count"] == 7

    # Export JSON template
    export_resp = client.get("/api/profile/export-json")
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert exported["schema_version"] == "1.0"
    assert len(exported["subjects"]) == 7
    assert (isolated_env / "exports" / "semester_template_export.json").is_file()

    # Re-import with replace=true
    import_resp = client.post("/api/profile/import-json?replace=true", json=exported)
    assert import_resp.status_code == 200
    assert import_resp.json()["imported_subjects"] == 7


def test_elective_batch_filtering_conflict_check_and_dynamic_wakeup(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")

    # Pick a known week starting Monday 2026-12-14
    # Monday (2026-12-14): 09:00 first class, 45 min buffer -> 08:15 wake-up, 5.5 hrs -> Heavy
    mon = client.get("/api/timetable/day/2026-12-14").json()
    assert mon["day_name"] == "Monday"
    assert mon["active_class_hours"] == 5.5
    assert mon["day_weight"] == "Heavy"
    assert mon["wake_up"]["recommended_wake_up_time"] == "08:15:00"
    assert mon["wake_up"]["capped_by_sleep_anchor"] is False

    # Tuesday (2026-12-15): 10:00 first class, 45 min buffer -> raw 09:15, capped at 09:00 sleep anchor!
    tue = client.get("/api/timetable/day/2026-12-15").json()
    assert tue["active_class_hours"] == 3.0
    assert tue["day_weight"] == "Moderate"
    assert tue["wake_up"]["raw_wake_up_time"] == "09:15:00"
    assert tue["wake_up"]["recommended_wake_up_time"] == "09:00:00"
    assert tue["wake_up"]["capped_by_sleep_anchor"] is True

    # Wednesday (2026-12-16): B2 lab at 15:00-17:30 must be filtered out for B1 user!
    wed = client.get("/api/timetable/day/2026-12-16").json()
    assert all(s["batch_filter"] != "B2" for s in wed["slots"])
    assert wed["active_class_hours"] == 4.0

    # Friday (2026-12-18): Unenrolled elective CS352 must be filtered out!
    fri = client.get("/api/timetable/day/2026-12-18").json()
    assert all(s["subject_code"] != "CS352" for s in fri["slots"])
    assert fri["active_class_hours"] == 1.0
    assert fri["day_weight"] == "Light"

    # Cancel Monday 09:00 class -> first class becomes 10:00 -> wake-up capped at 09:00!
    first_slot = mon["slots"][0]
    ov_resp = client.post(
        "/api/timetable/overrides",
        json={
            "override_date": "2026-12-14",
            "slot_id": first_slot["slot_id"],
            "subject_id": first_slot["subject_id"],
            "action": "cancel",
            "details": {"reason": "Prof at conference"},
        },
    )
    assert ov_resp.status_code == 201
    mon_after = client.get("/api/timetable/day/2026-12-14").json()
    assert mon_after["active_class_hours"] == 4.5
    assert mon_after["day_weight"] == "Moderate"
    assert mon_after["wake_up"]["recommended_wake_up_time"] == "09:00:00"

    # Overlap detection: adding a conflicting Monday 10:30-11:30 slot for enrolled subject returns 409
    conflict_resp = client.post(
        "/api/timetable/slots",
        json={
            "subject_id": first_slot["subject_id"],
            "day_of_week": 0,
            "start_time": "10:30:00",
            "end_time": "11:30:00",
            "slot_type": "lecture",
        },
    )
    assert conflict_resp.status_code == 409


def test_syllabus_exact_completion_and_lecture_links(client: TestClient) -> None:
    sub_resp = client.post(
        "/api/subjects",
        json={"code": "CS399", "name": "Compiler Design", "credits": 4.0},
    )
    assert sub_resp.status_code == 201
    sub_id = sub_resp.json()["id"]

    unit_resp = client.post(
        f"/api/subjects/{sub_id}/units",
        json={"unit_number": 1, "title": "Lexical & Syntax Analysis"},
    )
    unit_id = unit_resp.json()["id"]

    # Create 20 topics (3 completed -> exact 15.0% completion!)
    topic_ids: list[int] = []
    for i in range(20):
        t_resp = client.post(
            f"/api/subjects/units/{unit_id}/topics",
            json={
                "title": f"Topic {i + 1}",
                "exam_weight": "high_pyq" if i < 5 else "medium",
                "is_completed": i < 2,
            },
        )
        assert t_resp.status_code == 201
        topic_ids.append(t_resp.json()["id"])

    # Toggle 3rd topic completed -> 3 / 20 = 15.0%
    patch_resp = client.patch(
        f"/api/subjects/topics/{topic_ids[2]}",
        json={"is_completed": True},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["completion_pct"] == 15.0

    # Add lecture hyperlink
    link_resp = client.post(
        f"/api/subjects/{sub_id}/links",
        json={
            "unit_id": unit_id,
            "topic_id": topic_ids[0],
            "title": "LL(1) & LR Parsing Walkthrough",
            "url": "https://youtube.com/watch?v=compiler123",
            "platform": "youtube",
        },
    )
    assert link_resp.status_code == 201
    detail = client.get(f"/api/subjects/{sub_id}").json()
    assert detail["summary"]["completion_pct"] == 15.0
    assert len(detail["lecture_links"]) == 1


def test_local_vault_upload_search_preview_and_path_traversal_jail(
    client: TestClient, db_session: Session, isolated_env: Path
) -> None:
    client.post("/api/profile/seed-demo")
    subjects = client.get("/api/subjects?enrolled_only=true").json()
    coa_id = next(s["id"] for s in subjects if s["code"] == "CS301")
    detail = client.get(f"/api/subjects/{coa_id}").json()
    unit_id = detail["units"][0]["id"]

    # Upload a PDF with a malicious path-traversal filename; sanitizer must strip traversal
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    upload_resp = client.post(
        "/api/vault/upload",
        data={"subject_id": str(coa_id), "unit_id": str(unit_id), "tags": "PYQ,Cache"},
        files={"file": ("../../outside_escape.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert upload_resp.status_code == 201
    mat = upload_resp.json()
    assert mat["filename"] == "outside_escape.pdf"
    assert ".." not in mat["relative_local_path"]
    assert not (isolated_env / "outside_escape.pdf").exists()

    # Search by tag
    search_resp = client.get("/api/vault?q=cache")
    assert search_resp.status_code == 200
    assert any(m["id"] == mat["id"] for m in search_resp.json())

    # Serve inline file preview
    serve_resp = client.get(f"/api/vault/{mat['id']}/file")
    assert serve_resp.status_code == 200
    assert serve_resp.content == pdf_bytes

    # Direct path-jail security test: tampering relative_local_path in DB must return 403!
    db_record = db_session.get(StudyMaterial, mat["id"])
    assert db_record is not None
    db_record.relative_local_path = "../../.env"
    db_session.commit()

    tampered_resp = client.get(f"/api/vault/{mat['id']}/file")
    assert tampered_resp.status_code == 403

    with pytest.raises(HTTPException) as exc_info:
        resolve_jailed_vault_path("../student_os_test.db")
    assert exc_info.value.status_code == 403


def test_decimal_attendance_precision_threshold_100_and_sqlite_null_slot_uniqueness(
    client: TestClient, db_session: Session
) -> None:
    # 1. Exact IEEE-754 float boundary tests using Decimal
    exact_edge = compute_attendance_math(attended=17, missed=3, cancelled=2, threshold_pct=85.0)
    assert exact_edge.conducted == 20
    assert exact_edge.attendance_pct == 85.0
    assert exact_edge.is_above_threshold is True
    assert exact_edge.safe_skips == 0
    assert exact_edge.recovery_classes_needed == 0

    below = compute_attendance_math(attended=11, missed=5, cancelled=1, threshold_pct=75.0)
    assert below.attendance_pct == 68.75
    assert below.safe_skips == 0
    assert below.recovery_classes_needed == 4

    above = compute_attendance_math(attended=17, missed=3, cancelled=0, threshold_pct=75.0)
    assert above.safe_skips == 2

    # 2. Guard against attendance_threshold >= 100 (no ZeroDivisionError!)
    perfect_100 = compute_attendance_math(attended=10, missed=0, cancelled=0, threshold_pct=100.0)
    assert perfect_100.is_above_threshold is True
    assert perfect_100.safe_skips == 0
    assert perfect_100.recovery_classes_needed == 0
    assert perfect_100.can_recover is True

    missed_at_100 = compute_attendance_math(attended=9, missed=1, cancelled=0, threshold_pct=100.0)
    assert missed_at_100.is_above_threshold is False
    assert missed_at_100.safe_skips == 0
    assert missed_at_100.recovery_classes_needed is None
    assert missed_at_100.can_recover is False

    # 3. SQLite NULL slot_id idempotency & partial unique index enforcement
    sub_resp = client.post(
        "/api/subjects",
        json={"code": "CS388", "name": "Computer Networks", "credits": 4.0},
    )
    sub_id = sub_resp.json()["id"]
    target_day = date(2026, 12, 14)

    r1 = client.post(
        "/api/attendance/log",
        json={
            "subject_id": sub_id,
            "class_date": target_day.isoformat(),
            "slot_id": None,
            "status": "attended",
        },
    )
    assert r1.status_code == 200

    # Second API call with slot_id=None updates existing record rather than duplicating
    r2 = client.post(
        "/api/attendance/log",
        json={
            "subject_id": sub_id,
            "class_date": target_day.isoformat(),
            "slot_id": None,
            "status": "missed",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["log"]["id"] == r1.json()["log"]["id"]
    assert r2.json()["stats"]["missed"] == 1
    assert r2.json()["stats"]["attended"] == 0

    rows = db_session.scalars(
        select(AttendanceLog).where(
            AttendanceLog.subject_id == sub_id, AttendanceLog.class_date == target_day
        )
    ).all()
    assert len(rows) == 1

    # Direct DB insert bypassing service must STILL fail with IntegrityError via partial unique index!
    db_session.add(
        AttendanceLog(
            subject_id=sub_id,
            class_date=target_day,
            slot_id=None,
            status="attended",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_sgpa_and_required_end_sem_calculator(client: TestClient) -> None:
    client.post("/api/profile/seed-demo")
    sgpa_resp = client.get("/api/subjects/sgpa/calculate")
    assert sgpa_resp.status_code == 200
    data = sgpa_resp.json()
    assert data["total_enrolled_credits"] == 21.0
    assert 8.0 <= data["target_sgpa"] <= 10.0

    # Find CS301 (internal 28/40, target A = 80 cutoff -> needs 52/60 in end-sem, achievable!)
    coa = next(s for s in data["subjects"] if s["subject_code"] == "CS301")
    assert coa["required_end_sem_marks"] == 52.0
    assert coa["is_achievable"] is True

    # What-if simulation: if CS301 internal_marks were 20/40 and target_grade = "O" (90 cutoff -> needs 70/60 -> unattainable!)
    sim_resp = client.post(
        "/api/subjects/sgpa/calculate",
        json={
            "overrides": [
                {"subject_id": coa["subject_id"], "internal_marks": 20.0, "target_grade": "O"}
            ]
        },
    )
    assert sim_resp.status_code == 200
    coa_sim = next(
        s for s in sim_resp.json()["subjects"] if s["subject_code"] == "CS301"
    )
    assert coa_sim["required_end_sem_marks"] == 70.0
    assert coa_sim["is_achievable"] is False
