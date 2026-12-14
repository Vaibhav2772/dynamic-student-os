"""Phase 4 Verification Suite — River Online ML Engine, Persistence, Focus Timer & Thread Safety."""

from __future__ import annotations

import threading
from datetime import date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.ml.engine import OnlineMLEngine, get_ml_engine
from app.ml.features import build_model_a_features


def test_seed_synthetic_creates_artifacts_and_non_monotonic_peak_focus(
    client: TestClient, isolated_env: Path
) -> None:
    seed_resp = client.post("/api/ml/seed-synthetic?num_days=120")
    assert seed_resp.status_code == 200
    body = seed_resp.json()
    assert body["seeded"] is True
    assert body["metadata"]["synthetic_days"] == 120
    assert body["metadata"]["synthetic_sessions"] >= 360

    models_dir = isolated_env / "ml_models"
    for fname in (
        "beat_ai_predictor.joblib",
        "time_estimator.joblib",
        "peak_focus_classifier.joblib",
        "block_optimizer.joblib",
        "sklearn_baseline.joblib",
        "metadata.json",
    ):
        assert (models_dir / fname).is_file(), f"Missing artifact: {fname}"

    # Verify Model C learned a non-monotonic daily focus curve (morning + evening peaks > late-night & dip)
    engine = get_ml_engine()
    p_10am = engine.predict_focus_probability(hour_of_day=10, classes_attended_today=2, subject_difficulty=3, day_of_week=2)
    p_2pm = engine.predict_focus_probability(hour_of_day=14, classes_attended_today=2, subject_difficulty=3, day_of_week=2)
    p_8pm = engine.predict_focus_probability(hour_of_day=20, classes_attended_today=2, subject_difficulty=3, day_of_week=2)
    p_3am = engine.predict_focus_probability(hour_of_day=3, classes_attended_today=2, subject_difficulty=3, day_of_week=2)

    assert p_10am > p_3am
    assert p_8pm > p_3am
    # Non-monotonicity check: evening peak beats afternoon dip OR morning peak beats afternoon dip
    assert (p_10am > p_2pm) or (p_8pm > p_2pm)


def test_river_predict_one_to_learn_one_persistence_cycle(
    isolated_env: Path,
) -> None:
    engine = get_ml_engine()
    engine.reset_and_reseed(num_days=120, seed=42)

    # 1. Model A (Beat the AI): predict_one -> learn_one -> reload from disk
    holiday_feats = build_model_a_features(
        day_type="holiday",
        scheduled_class_hours=0.0,
        prior_day_class_hours=4.0,
        prior_day_study_hours=2.0,
        days_to_nearest_exam=5,
        avg_session_length_7d=50.0,
        early_exit_rate_7d=0.15,
        pending_monthly_task_hours=12.0,
        wake_up_time_decimal=9.0,
    )
    pred_a_before = engine.predict_daily_study_hours(holiday_feats)
    assert 0.5 <= pred_a_before <= 12.0

    # Push target strongly upward and verify persisted weights survive fresh reload
    for _ in range(5):
        engine.learn_daily_study_hours(holiday_feats, 9.5)
    pred_a_after = engine.predict_daily_study_hours(holiday_feats)
    assert pred_a_after != pred_a_before

    fresh_engine = OnlineMLEngine()
    assert fresh_engine.predict_daily_study_hours(holiday_feats) == pred_a_after

    # 2. Model B (Time-Estimation Corrector): outlier clipping [0.3, 3.0] & persistence
    ratio_before = engine.predict_time_ratio(subject_id=99, task_type="assignment", hour_of_day=15)
    # Extreme 50x outlier must be clipped to 3.0 cleanly without blowing up regression
    for _ in range(4):
        engine.learn_time_ratio(
            subject_id=99,
            task_type="assignment",
            hour_of_day=15,
            planned_mins=10.0,
            actual_mins=500.0,
        )
    ratio_after = engine.predict_time_ratio(subject_id=99, task_type="assignment", hour_of_day=15)
    assert 0.5 <= ratio_after <= 2.5
    assert ratio_after > ratio_before

    reloaded_b = OnlineMLEngine()
    assert reloaded_b.predict_time_ratio(subject_id=99, task_type="assignment", hour_of_day=15) == ratio_after

    # 3. Model C (Peak Focus Classifier): predict_proba_one -> learn_one -> reload
    p_before = engine.predict_focus_probability(hour_of_day=16, classes_attended_today=3, subject_difficulty=4, day_of_week=1)
    for _ in range(6):
        engine.learn_focus_session(
            hour_of_day=16,
            classes_attended_today=3,
            subject_difficulty=4,
            day_of_week=1,
            completed_without_early_exit=False,
        )
    p_after = engine.predict_focus_probability(hour_of_day=16, classes_attended_today=3, subject_difficulty=4, day_of_week=1)
    assert p_after < p_before
    assert OnlineMLEngine().predict_focus_probability(hour_of_day=16, classes_attended_today=3, subject_difficulty=4, day_of_week=1) == p_after

    # 4. Model D (Adaptive Block Size & Slippage Risk)
    for _ in range(5):
        engine.learn_block_size(subject_id=77, actual_mins=75.0, completed_without_early_exit=True)
    opt_mins = OnlineMLEngine().predict_optimal_block_mins(subject_id=77)
    assert 50 <= opt_mins <= 90

    risk_low, _, _ = engine.predict_syllabus_slippage_risk(remaining_raw_hours=1.5, days_until_exam=10, subject_id=1)
    risk_high, _, _ = engine.predict_syllabus_slippage_risk(remaining_raw_hours=24.0, days_until_exam=3, subject_id=1)
    assert risk_high > risk_low


def test_focus_timer_session_logging_beat_the_ai_and_rollover(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")

    subjects = client.get("/api/subjects?enrolled_only=true").json()
    tasks = client.get("/api/routine/tasks").json()
    sub_id = subjects[0]["id"]
    task_id = tasks[0]["id"]

    beat_before = client.get("/api/ml/beat-ai/today").json()
    predicted = beat_before["predicted_study_hours"]
    assert predicted > 0.0
    assert beat_before["logged_study_hours"] == 0.0
    assert beat_before["beat_ai_won"] is False

    # Log enough study minutes to exceed today's AI prediction
    target_mins = max(60.0, round(predicted * 60.0 + 30.0, 1))
    now_dt = datetime.now().replace(minute=0, second=0, microsecond=0)
    log_resp = client.post(
        "/api/ml/sessions",
        json={
            "subject_id": sub_id,
            "task_id": task_id,
            "task_type": "revision",
            "started_at": now_dt.isoformat(),
            "planned_mins": target_mins,
            "actual_mins": target_mins,
            "completed_without_early_exit": True,
        },
    )
    assert log_resp.status_code == 201
    log_body = log_resp.json()
    assert log_body["beat_ai_today"]["beat_ai_won"] is True
    assert log_body["beat_ai_today"]["progress_pct"] == 100.0
    assert log_body["updated_optimal_block_mins"] >= 20

    # Verify linked MonthlyTask got credited completed_hours
    tasks_after = client.get("/api/routine/tasks").json()
    updated_task = next(t for t in tasks_after if t["id"] == task_id)
    assert updated_task["completed_hours"] > 0.0

    # Trigger nightly Model A learn_one rollover
    roll_resp = client.post(f"/api/ml/rollover-day?summary_date={date.today().isoformat()}")
    assert roll_resp.status_code == 200
    assert roll_resp.json()["beat_ai_won"] is True


def test_ml_insights_endpoint_and_concurrent_thread_safety(
    client: TestClient,
) -> None:
    client.post("/api/profile/seed-demo")

    ins_resp = client.get("/api/ml/insights")
    assert ins_resp.status_code == 200
    ins = ins_resp.json()
    assert len(ins["peak_focus_heatmap"]) == 168  # 7 days * 24 hours
    assert len(ins["hourly_focus_curve"]) == 24
    assert len(ins["top_focus_windows"]) == 3
    assert len(ins["subject_metrics"]) >= 5
    assert len(ins["slippage_risks"]) >= 1

    # Stress-test thread-locked online learn_one + atomic os.replace persistence concurrently
    engine = get_ml_engine()
    errors: list[Exception] = []

    def _worker(idx: int) -> None:
        try:
            for step in range(4):
                engine.learn_time_ratio(1, "revision", (9 + idx + step) % 24, 45.0, 52.0)
                engine.learn_focus_session((9 + idx + step) % 24, 2, 3, idx % 7, step % 2 == 0)
                engine.learn_block_size(1, 50.0, True)
                _ = engine.predict_focus_probability(10, 2, 3, 1)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Concurrency errors occurred: {errors}"
    # Verify disk artifacts remain uncorrupted and loadable
    reloaded = OnlineMLEngine()
    assert 0.0 < reloaded.predict_focus_probability(10, 2, 3, 1) < 1.0


def test_utc_focus_session_normalization_and_clean_demo_reset(
    client: TestClient,
) -> None:
    from datetime import datetime, timezone

    client.post("/api/profile/seed-demo?reset=true")
    utc_now = datetime.now(timezone.utc)
    expected_local_hour = utc_now.astimezone().hour

    resp = client.post(
        "/api/ml/sessions",
        json={
            "task_type": "revision",
            "planned_mins": 30,
            "actual_mins": 30,
            "completed_without_early_exit": True,
            "started_at": utc_now.isoformat().replace("+00:00", "Z"),
            "ended_at": utc_now.isoformat().replace("+00:00", "Z"),
        },
    )
    assert resp.status_code == 201
    assert resp.json()["session"]["hour_of_day"] == expected_local_hour

    # Resetting the demo workspace must wipe stale StudySession records cleanly
    reset_resp = client.post("/api/profile/seed-demo?reset=true")
    assert reset_resp.status_code == 200
    assert client.get("/api/ml/sessions").json() == []
