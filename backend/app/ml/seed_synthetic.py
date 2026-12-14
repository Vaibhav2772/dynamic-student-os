"""120-Day Synthetic Student Study Log Simulator & Cold-Start Pre-Trainer."""

from __future__ import annotations

import json
import math
import os
import random
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from river import compose, linear_model, optim, preprocessing
from sklearn.linear_model import LogisticRegression as SklearnLogisticRegression
from sklearn.linear_model import Ridge as SklearnRidge
from sklearn.metrics import accuracy_score, mean_absolute_error
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml.features import (
    build_model_a_features,
    build_model_b_features,
    build_model_c_features,
)
from app.models.ml_logs import DailyHabitSummary


def atomic_joblib_save(obj: Any, target_path: Path) -> None:
    """Persist joblib artifact atomically using temp file + os.replace()."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + f".{os.getpid()}.tmp")
    joblib.dump(obj, tmp_path)
    os.replace(tmp_path, target_path)


def create_fresh_model_a() -> Any:
    cat = compose.Select("day_type") | preprocessing.OneHotEncoder()
    num = (
        compose.Select(
            "scheduled_class_hours",
            "prior_day_class_hours",
            "prior_day_study_hours",
            "days_to_nearest_exam",
            "exam_urgency_inv",
            "avg_session_length_7d",
            "early_exit_rate_7d",
            "pending_monthly_task_hours",
            "wake_up_time_decimal",
        )
        | preprocessing.StandardScaler()
    )
    return (cat + num) | linear_model.LinearRegression(
        optimizer=optim.SGD(0.015),
        intercept_lr=0.05,
        l2=0.005,
    )


def create_fresh_model_b() -> Any:
    cat = compose.Select("subject_key", "task_type", "hour_bucket") | preprocessing.OneHotEncoder()
    num = compose.Select("hour_sin", "hour_cos") | preprocessing.StandardScaler()
    return (cat + num) | linear_model.LinearRegression(
        optimizer=optim.SGD(0.025),
        intercept_lr=0.04,
        l2=0.01,
    )


def create_fresh_model_c() -> Any:
    cat = compose.Select("hour_bin", "dow_bin") | preprocessing.OneHotEncoder()
    num = (
        compose.Select(
            "hour_sin1",
            "hour_cos1",
            "hour_sin2",
            "hour_cos2",
            "dow_sin",
            "dow_cos",
            "classes_attended_today",
            "subject_difficulty",
        )
        | preprocessing.StandardScaler()
    )
    return (cat + num) | linear_model.LogisticRegression(
        optimizer=optim.SGD(0.05),
        l2=0.005,
    )


def _true_non_monotonic_focus_prob(
    hour: int, classes_today: int, difficulty: int, dow: int
) -> float:
    """
    Realistic bimodal student circadian focus curve:
    - Morning peak around 09:00–11:30
    - Post-lunch afternoon dip around 13:30–15:30
    - Secondary evening deep-work peak around 19:30–22:00
    - Steep late-night exhaustion 01:00–05:00
    """
    morning_peak = 0.42 * math.exp(-((hour - 10.0) ** 2) / 5.5)
    evening_peak = 0.34 * math.exp(-((hour - 20.5) ** 2) / 5.0)
    post_lunch_dip = -0.22 * math.exp(-((hour - 14.5) ** 2) / 2.2)
    late_night_fatigue = -0.42 if (0 <= hour <= 5 or hour == 23) else 0.0
    class_fatigue = -0.045 * classes_today
    diff_effect = -0.03 * max(0, difficulty - 3)
    weekend_boost = 0.04 if dow in (5, 6) else 0.0

    logit = 0.15 + 3.0 * (
        morning_peak
        + evening_peak
        + post_lunch_dip
        + late_night_fatigue
        + class_fatigue
        + diff_effect
        + weekend_boost
    )
    return float(1.0 / (1.0 + math.exp(-logit)))


def generate_and_pretrain_models(
    models_dir: Path | None = None,
    num_days: int = 120,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Simulate `num_days` (default 120) of realistic student study logs, pre-train
    scikit-learn baseline artifacts + River online pipelines (Models A, B, C, D),
    and persist them atomically into `./local_data/ml_models/`.
    """
    out_dir = (models_dir or get_settings().ml_models_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    model_a = create_fresh_model_a()
    model_b = create_fresh_model_b()
    model_c = create_fresh_model_c()

    # Block optimizer state (Model D): per-subject EWMA optimal uninterrupted duration + sample counts
    block_optimizer_state: dict[str, Any] = {
        "global_optimal_mins": 45.0,
        "global_samples": 0,
        "by_subject": {},  # subject_key -> {"optimal_mins": float, "samples": int}
    }
    model_b_counts: dict[str, int] = {}

    # Track arrays for scikit-learn cold-start baseline validation
    sk_a_X: list[list[float]] = []
    sk_a_y: list[float] = []
    sk_c_X: list[list[float]] = []
    sk_c_y: list[int] = []

    prior_class_hrs = 3.0
    prior_study_hrs = 2.5
    recent_session_lens: list[float] = [45.0] * 10
    recent_early_exits: list[int] = [0, 0, 1, 0, 0, 0, 1, 0, 0, 0]

    # Typical weekly class load pattern (Mon Heavy .. Sun Free)
    dow_class_hours = {0: 5.5, 1: 3.0, 2: 4.0, 3: 2.0, 4: 1.0, 5: 0.0, 6: 0.0}
    subject_bias = {
        1: (4, 1.25, 50.0),  # COA: takes ~1.25x estimated, ~50m uninterrupted
        2: (4, 1.15, 48.0),  # OS
        3: (3, 1.05, 45.0),  # DBMS
        4: (5, 1.32, 55.0),  # Algorithms
        5: (3, 0.95, 40.0),  # ML
        7: (3, 1.10, 60.0),  # Lab
    }
    task_types = ["revision", "assignment", "pyq_practice", "lab", "micro", "project"]
    task_type_bias = {
        "revision": 1.02,
        "assignment": 1.18,
        "pyq_practice": 1.12,
        "lab": 1.15,
        "micro": 0.85,
        "project": 1.25,
    }

    synthetic_daily_records: list[dict[str, Any]] = []
    start_sim_date = date.today() - timedelta(days=num_days)
    total_sessions_trained = 0

    for day_idx in range(num_days):
        cur_date = start_sim_date + timedelta(days=day_idx)
        dow = cur_date.weekday()
        is_holiday = (day_idx % 19 == 0) and dow < 5
        sched_hrs = 0.0 if is_holiday else dow_class_hours[dow]

        if is_holiday:
            day_type = "holiday"
        elif sched_hrs == 0.0:
            day_type = "free"
        elif sched_hrs < 2.5:
            day_type = "light"
        elif sched_hrs <= 4.5:
            day_type = "moderate"
        else:
            day_type = "heavy"

        # Periodic exams every ~30 days
        days_to_exam = 30 - (day_idx % 30)
        pending_task_hrs = float(np.clip(8.0 + 12.0 * (1.0 - days_to_exam / 30.0) + rng.uniform(-2.0, 3.0), 2.0, 35.0))
        wake_dec = 8.25 if sched_hrs >= 4.0 else (8.75 if sched_hrs > 0 else 9.0)

        avg_len_7d = float(np.mean(recent_session_lens[-15:]))
        early_rate_7d = float(np.mean(recent_early_exits[-15:]))

        x_a = build_model_a_features(
            day_type=day_type,
            scheduled_class_hours=sched_hrs,
            prior_day_class_hours=prior_class_hrs,
            prior_day_study_hours=prior_study_hrs,
            days_to_nearest_exam=days_to_exam,
            avg_session_length_7d=avg_len_7d,
            early_exit_rate_7d=early_rate_7d,
            pending_monthly_task_hours=pending_task_hrs,
            wake_up_time_decimal=wake_dec,
        )

        # True synthetic study hours combining class load, holiday effect, exam surge, and fatigue
        exam_surge = 2.4 * math.exp(-days_to_exam / 6.5)
        free_boost = 1.75 if sched_hrs == 0.0 else max(0.0, 1.3 - 0.28 * sched_hrs)
        fatigue = -0.14 * prior_class_hrs - 0.7 * early_rate_7d
        true_study_hrs = float(
            np.clip(
                1.45 + free_boost + exam_surge + fatigue + 0.04 * pending_task_hrs + float(np_rng.normal(0.0, 0.42)),
                0.4,
                9.5,
            )
        )

        pred_before = float(np.clip(model_a.predict_one(x_a), 0.25, 12.0))
        model_a.learn_one(x_a, true_study_hrs)

        sk_a_X.append(
            [
                sched_hrs,
                prior_class_hrs,
                prior_study_hrs,
                float(days_to_exam),
                1.0 / (days_to_exam + 2.0),
                avg_len_7d,
                early_rate_7d,
                pending_task_hrs,
                wake_dec,
            ]
        )
        sk_a_y.append(true_study_hrs)

        synthetic_daily_records.append(
            {
                "summary_date": cur_date,
                "day_type": day_type,
                "scheduled_class_hours": sched_hrs,
                "total_study_hours": round(true_study_hrs, 2),
                "predicted_study_hours": round(pred_before if day_idx >= 10 else true_study_hrs * 0.96, 2),
                "beat_ai_won": true_study_hrs >= pred_before,
                "wake_up_time": time(int(wake_dec), int((wake_dec % 1) * 60)),
                "days_to_nearest_exam": days_to_exam,
            }
        )

        # Simulate 3–5 individual study sessions per day across hours 0..23 so Models B, C, D cover full clock
        sessions_today = 4 if sched_hrs <= 2.5 else 3
        classes_attended = int(round(sched_hrs))
        for _ in range(sessions_today):
            sub_id = rng.choice(list(subject_bias.keys()))
            diff, sub_ratio, opt_len = subject_bias[sub_id]
            t_type = rng.choice(task_types)
            # Sample across full 24h (with heavier weight on daytime/evening)
            if rng.random() < 0.78:
                hour = rng.choice([8, 9, 10, 11, 13, 14, 15, 16, 17, 19, 20, 21, 22])
            else:
                hour = rng.randint(0, 23)

            planned_mins = float(rng.choice([30, 45, 50, 60, 75]))
            p_focus = _true_non_monotonic_focus_prob(hour, classes_attended, diff, dow)
            completed = rng.random() < p_focus

            if completed:
                raw_ratio = sub_ratio * task_type_bias[t_type] * (1.0 + float(np_rng.normal(0.0, 0.10)))
                actual_mins = float(np.clip(planned_mins * raw_ratio, 15.0, 150.0))
                # Update block optimizer EWMA on uninterrupted sessions
                sub_key = f"sub_{sub_id}"
                cur_state = block_optimizer_state["by_subject"].get(
                    sub_key, {"optimal_mins": 45.0, "samples": 0}
                )
                n_s = cur_state["samples"] + 1
                alpha = max(0.08, 1.0 / min(n_s, 12))
                target_block = float(np.clip(opt_len + float(np_rng.normal(0, 6)), 20.0, 90.0))
                cur_state["optimal_mins"] = (1 - alpha) * cur_state["optimal_mins"] + alpha * target_block
                cur_state["samples"] = n_s
                block_optimizer_state["by_subject"][sub_key] = cur_state
                block_optimizer_state["global_samples"] += 1
                block_optimizer_state["global_optimal_mins"] = (
                    0.95 * block_optimizer_state["global_optimal_mins"] + 0.05 * target_block
                )
            else:
                actual_mins = float(np.clip(planned_mins * rng.uniform(0.35, 0.75), 10.0, planned_mins))

            # Model B learn_one with strict [0.3, 3.0] target clipping
            clipped_ratio = float(np.clip(actual_mins / max(1.0, planned_mins), 0.3, 3.0))
            x_b = build_model_b_features(sub_id, t_type, hour)
            model_b.learn_one(x_b, clipped_ratio)
            s_key = f"sub_{sub_id}"
            model_b_counts[s_key] = model_b_counts.get(s_key, 0) + 1

            # Model C learn_one
            x_c = build_model_c_features(hour, classes_attended, diff, dow)
            model_c.learn_one(x_c, completed)

            sk_c_X.append(
                [
                    math.sin(2.0 * math.pi * hour / 24.0),
                    math.cos(2.0 * math.pi * hour / 24.0),
                    math.sin(4.0 * math.pi * hour / 24.0),
                    math.cos(4.0 * math.pi * hour / 24.0),
                    float(classes_attended),
                    float(diff),
                ]
            )
            sk_c_y.append(1 if completed else 0)

            recent_session_lens.append(actual_mins)
            recent_early_exits.append(0 if completed else 1)
            total_sessions_trained += 1

        prior_class_hrs = sched_hrs
        prior_study_hrs = true_study_hrs

    # Fit scikit-learn baseline artifacts for Day-1 cold-start telemetry
    X_a_arr = np.array(sk_a_X)
    y_a_arr = np.array(sk_a_y)
    sk_reg = SklearnRidge(alpha=1.0).fit(X_a_arr, y_a_arr)
    sk_a_mae = float(mean_absolute_error(y_a_arr, sk_reg.predict(X_a_arr)))

    X_c_arr = np.array(sk_c_X)
    y_c_arr = np.array(sk_c_y)
    sk_clf = SklearnLogisticRegression(max_iter=300).fit(X_c_arr, y_c_arr)
    sk_c_acc = float(accuracy_score(y_c_arr, sk_clf.predict(X_c_arr)))

    # Atomic persistence of all artifacts
    atomic_joblib_save(model_a, out_dir / "beat_ai_predictor.joblib")
    atomic_joblib_save(
        {"model": model_b, "sample_counts": model_b_counts},
        out_dir / "time_estimator.joblib",
    )
    atomic_joblib_save(model_c, out_dir / "peak_focus_classifier.joblib")
    atomic_joblib_save(block_optimizer_state, out_dir / "block_optimizer.joblib")
    atomic_joblib_save(
        {"ridge_study_hours": sk_reg, "logreg_focus": sk_clf},
        out_dir / "sklearn_baseline.joblib",
    )

    metadata = {
        "seeded_at": datetime.now(timezone.utc).isoformat(),
        "synthetic_days": num_days,
        "synthetic_sessions": total_sessions_trained,
        "online_updates": {
            "model_a": 0,
            "model_b": 0,
            "model_c": 0,
            "model_d": 0,
        },
        "sklearn_baseline_metrics": {
            "study_hours_mae": round(sk_a_mae, 3),
            "peak_focus_accuracy": round(sk_c_acc, 3),
        },
        "artifacts": [
            "beat_ai_predictor.joblib",
            "time_estimator.joblib",
            "peak_focus_classifier.joblib",
            "block_optimizer.joblib",
            "sklearn_baseline.joblib",
        ],
    }
    meta_path = out_dir / "metadata.json"
    tmp_meta = meta_path.with_suffix(".json.tmp")
    tmp_meta.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    os.replace(tmp_meta, meta_path)

    return {
        "metadata": metadata,
        "recent_daily_records": synthetic_daily_records[-14:],
    }


def backfill_recent_habit_summaries_if_empty(
    db: Session, recent_records: list[dict[str, Any]]
) -> int:
    """Populate trailing 14-day habit summaries if DB has zero summaries yet (cold-start chart UX)."""
    existing = db.scalars(select(DailyHabitSummary).limit(1)).first()
    if existing is not None:
        return 0
    inserted = 0
    today = date.today()
    for rec in recent_records:
        if rec["summary_date"] >= today:
            continue
        db.add(DailyHabitSummary(**rec))
        inserted += 1
    db.commit()
    return inserted
