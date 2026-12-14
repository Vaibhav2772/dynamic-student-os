"""Thread-Safe River Online Learning Engine (Models A, B, C, D) with Atomic Joblib Persistence."""

from __future__ import annotations

import json
import math
import os
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import joblib
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.ml.features import (
    build_model_b_features,
    build_model_c_features,
    extract_day_model_a_features,
)
from app.ml.seed_synthetic import (
    atomic_joblib_save,
    backfill_recent_habit_summaries_if_empty,
    generate_and_pretrain_models,
)
from app.models.ml_logs import DailyHabitSummary, StudySession
from app.models.routine import AcademicEvent
from app.models.subject_hub import SyllabusUnit
from app.models.timetable import Subject
from app.schemas.ml import (
    BeatTheAITodayResponse,
    DailyHabitHistoryPoint,
    HourlyFocusPoint,
    MLInsightsResponse,
    PeakFocusCell,
    SlippageRiskMetric,
    SubjectMLMetric,
)
from app.services.subject_vault_service import compute_syllabus_completion
from app.services.timetable_service import DAY_NAMES

RATIO_CLIP_MIN = 0.3
RATIO_CLIP_MAX = 3.0
BLOCK_MINS_MIN = 20
BLOCK_MINS_MAX = 90


class OnlineMLEngine:
    """
    Central online ML coordinator protected by a re-entrant threading lock.
    - Model A: "Beat the AI" Daily & Holiday Study Hours Predictor (River LinearRegression)
    - Model B: Personal Time-Estimation Corrector (River OneHot+Cyclical LinearRegression, clipped [0.3, 3.0])
    - Model C: Peak Focus Window Classifier (River OneHot+Harmonic LogisticRegression)
    - Model D: Adaptive Block-Size Optimizer (EWMA) + Syllabus Slippage Risk Calibrator
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._loaded_dir: Path | None = None
        self._model_a: Any = None
        self._model_b: Any = None
        self._model_b_counts: dict[str, int] = {}
        self._model_c: Any = None
        self._block_state: dict[str, Any] = {
            "global_optimal_mins": 45.0,
            "global_samples": 0,
            "by_subject": {},
        }
        self._metadata: dict[str, Any] = {}

    def _artifact_paths(self, base_dir: Path) -> dict[str, Path]:
        return {
            "model_a": base_dir / "beat_ai_predictor.joblib",
            "model_b": base_dir / "time_estimator.joblib",
            "model_c": base_dir / "peak_focus_classifier.joblib",
            "block": base_dir / "block_optimizer.joblib",
            "meta": base_dir / "metadata.json",
        }

    def _save_metadata_locked(self, base_dir: Path) -> None:
        meta_path = self._artifact_paths(base_dir)["meta"]
        self._metadata["last_updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp_path = meta_path.with_suffix(f".{os.getpid()}.json.tmp")
        tmp_path.write_text(json.dumps(self._metadata, indent=2), encoding="utf-8")
        os.replace(tmp_path, meta_path)

    def _ensure_loaded_locked(self) -> Path:
        base_dir = get_settings().ml_models_dir.resolve()
        paths = self._artifact_paths(base_dir)
        required_present = all(
            paths[k].is_file() for k in ("model_a", "model_b", "model_c", "block")
        )

        if self._loaded_dir == base_dir and self._model_a is not None and required_present:
            return base_dir

        if not required_present:
            generate_and_pretrain_models(models_dir=base_dir, num_days=120, seed=42)

        self._model_a = joblib.load(paths["model_a"])
        b_bundle = joblib.load(paths["model_b"])
        if isinstance(b_bundle, dict) and "model" in b_bundle:
            self._model_b = b_bundle["model"]
            self._model_b_counts = dict(b_bundle.get("sample_counts", {}))
        else:
            self._model_b = b_bundle
            self._model_b_counts = {}

        self._model_c = joblib.load(paths["model_c"])
        self._block_state = joblib.load(paths["block"])
        if paths["meta"].is_file():
            try:
                self._metadata = json.loads(paths["meta"].read_text(encoding="utf-8"))
            except Exception:
                self._metadata = {}
        else:
            self._metadata = {"online_updates": {"model_a": 0, "model_b": 0, "model_c": 0, "model_d": 0}}

        self._loaded_dir = base_dir
        return base_dir

    def reset_and_reseed(
        self, db: Session | None = None, num_days: int = 120, seed: int = 42
    ) -> dict[str, Any]:
        with self._lock:
            base_dir = get_settings().ml_models_dir.resolve()
            result = generate_and_pretrain_models(models_dir=base_dir, num_days=num_days, seed=seed)
            self._loaded_dir = None
            self._ensure_loaded_locked()
            backfilled = 0
            if db is not None:
                backfilled = backfill_recent_habit_summaries_if_empty(
                    db, result["recent_daily_records"]
                )
            return {
                "seeded": True,
                "models_dir": str(base_dir),
                "backfilled_habit_days": backfilled,
                "metadata": self._metadata,
            }

    # ------------------------------------------------------------------
    # Model A: "Beat the AI" Daily & Holiday Study Predictor
    # ------------------------------------------------------------------
    def predict_daily_study_hours(self, features: dict[str, Any]) -> float:
        with self._lock:
            self._ensure_loaded_locked()
            raw = float(self._model_a.predict_one(features))
            return round(max(0.5, min(12.0, raw)), 2)

    def learn_daily_study_hours(
        self, features: dict[str, Any], actual_study_hours: float
    ) -> float:
        with self._lock:
            base_dir = self._ensure_loaded_locked()
            clipped_target = float(max(0.0, min(14.0, actual_study_hours)))
            self._model_a.learn_one(features, clipped_target)
            atomic_joblib_save(self._model_a, self._artifact_paths(base_dir)["model_a"])
            updates = self._metadata.setdefault(
                "online_updates", {"model_a": 0, "model_b": 0, "model_c": 0, "model_d": 0}
            )
            updates["model_a"] = int(updates.get("model_a", 0)) + 1
            self._save_metadata_locked(base_dir)
            updated_pred = float(self._model_a.predict_one(features))
            return round(max(0.5, min(12.0, updated_pred)), 2)

    # ------------------------------------------------------------------
    # Model B: Personal Time-Estimation Corrector (ratio clipped [0.3, 3.0])
    # ------------------------------------------------------------------
    def predict_time_ratio(
        self, subject_id: int | None, task_type: str, hour_of_day: int
    ) -> float:
        with self._lock:
            self._ensure_loaded_locked()
            x = build_model_b_features(subject_id, task_type, hour_of_day)
            raw_pred = float(self._model_b.predict_one(x))
            raw_clamped = max(0.45, min(2.5, raw_pred))
            sub_key = f"sub_{subject_id}" if subject_id is not None else "sub_general"
            n = int(self._model_b_counts.get(sub_key, 0))
            # Bayesian shrinkage toward 1.0 when per-subject history is sparse
            weight = n / (n + 4.0)
            shrunk = weight * raw_clamped + (1.0 - weight) * 1.0
            return round(max(0.5, min(2.5, shrunk)), 3)

    def learn_time_ratio(
        self,
        subject_id: int | None,
        task_type: str,
        hour_of_day: int,
        planned_mins: float,
        actual_mins: float,
    ) -> float:
        with self._lock:
            base_dir = self._ensure_loaded_locked()
            raw_ratio = float(actual_mins) / max(1.0, float(planned_mins))
            clipped_ratio = max(RATIO_CLIP_MIN, min(RATIO_CLIP_MAX, raw_ratio))
            x = build_model_b_features(subject_id, task_type, hour_of_day)
            self._model_b.learn_one(x, clipped_ratio)
            sub_key = f"sub_{subject_id}" if subject_id is not None else "sub_general"
            self._model_b_counts[sub_key] = int(self._model_b_counts.get(sub_key, 0)) + 1

            atomic_joblib_save(
                {"model": self._model_b, "sample_counts": self._model_b_counts},
                self._artifact_paths(base_dir)["model_b"],
            )
            updates = self._metadata.setdefault(
                "online_updates", {"model_a": 0, "model_b": 0, "model_c": 0, "model_d": 0}
            )
            updates["model_b"] = int(updates.get("model_b", 0)) + 1
            self._save_metadata_locked(base_dir)
            return self.predict_time_ratio(subject_id, task_type, hour_of_day)

    def get_time_sample_count(self, subject_id: int | None) -> int:
        with self._lock:
            self._ensure_loaded_locked()
            sub_key = f"sub_{subject_id}" if subject_id is not None else "sub_general"
            return int(self._model_b_counts.get(sub_key, 0))

    # ------------------------------------------------------------------
    # Model C: Peak Focus Window Predictor (Non-Monotonic Binary Classifier)
    # ------------------------------------------------------------------
    def predict_focus_probability(
        self,
        hour_of_day: int,
        classes_attended_today: int,
        subject_difficulty: int,
        day_of_week: int,
    ) -> float:
        with self._lock:
            self._ensure_loaded_locked()
            x = build_model_c_features(
                hour_of_day=hour_of_day,
                classes_attended_today=classes_attended_today,
                subject_difficulty=subject_difficulty,
                day_of_week=day_of_week,
            )
            proba = self._model_c.predict_proba_one(x)
            p_true = float(proba.get(True, 0.5))
            return round(max(0.02, min(0.98, p_true)), 4)

    def learn_focus_session(
        self,
        hour_of_day: int,
        classes_attended_today: int,
        subject_difficulty: int,
        day_of_week: int,
        completed_without_early_exit: bool,
    ) -> float:
        with self._lock:
            base_dir = self._ensure_loaded_locked()
            x = build_model_c_features(
                hour_of_day=hour_of_day,
                classes_attended_today=classes_attended_today,
                subject_difficulty=subject_difficulty,
                day_of_week=day_of_week,
            )
            self._model_c.learn_one(x, bool(completed_without_early_exit))
            atomic_joblib_save(self._model_c, self._artifact_paths(base_dir)["model_c"])
            updates = self._metadata.setdefault(
                "online_updates", {"model_a": 0, "model_b": 0, "model_c": 0, "model_d": 0}
            )
            updates["model_c"] = int(updates.get("model_c", 0)) + 1
            self._save_metadata_locked(base_dir)
            return self.predict_focus_probability(
                hour_of_day, classes_attended_today, subject_difficulty, day_of_week
            )

    def build_peak_focus_heatmap(
        self, classes_attended_today: int = 2, subject_difficulty: int = 3
    ) -> tuple[list[PeakFocusCell], list[HourlyFocusPoint], list[str]]:
        with self._lock:
            self._ensure_loaded_locked()
            cells: list[PeakFocusCell] = []
            hourly_totals = [0.0] * 24

            for dow in range(7):
                for h in range(24):
                    prob = self.predict_focus_probability(
                        hour_of_day=h,
                        classes_attended_today=classes_attended_today,
                        subject_difficulty=subject_difficulty,
                        day_of_week=dow,
                    )
                    hourly_totals[h] += prob
                    cells.append(
                        PeakFocusCell(
                            day_of_week=dow,
                            day_name=DAY_NAMES[dow],
                            hour_of_day=h,
                            focus_probability=round(prob, 3),
                        )
                    )

            hourly_curve = [
                HourlyFocusPoint(
                    hour_of_day=h,
                    label=f"{h:02d}:00",
                    avg_focus_probability=round(hourly_totals[h] / 7.0, 3),
                )
                for h in range(24)
            ]

            top_hours = sorted(
                hourly_curve, key=lambda pt: pt.avg_focus_probability, reverse=True
            )[:3]
            top_windows = [
                f"{pt.hour_of_day:02d}:00–{(pt.hour_of_day + 1) % 24:02d}:00 "
                f"({round(pt.avg_focus_probability * 100)}%)"
                for pt in top_hours
            ]
            return cells, hourly_curve, top_windows

    # ------------------------------------------------------------------
    # Model D: Adaptive Block-Size Optimizer & Syllabus Slippage Risk
    # ------------------------------------------------------------------
    def predict_optimal_block_mins(
        self, subject_id: int | None = None, task_type: str = "revision"
    ) -> int:
        with self._lock:
            self._ensure_loaded_locked()
            global_opt = float(self._block_state.get("global_optimal_mins", 45.0))
            if subject_id is not None:
                sub_entry = self._block_state.get("by_subject", {}).get(f"sub_{subject_id}")
                if sub_entry and sub_entry.get("samples", 0) > 0:
                    n = float(sub_entry["samples"])
                    w = n / (n + 3.0)
                    opt = w * float(sub_entry["optimal_mins"]) + (1.0 - w) * global_opt
                else:
                    opt = global_opt
            else:
                opt = global_opt

            if task_type == "micro":
                opt = min(opt, 35.0)
            elif task_type in ("project", "lab"):
                opt = min(float(BLOCK_MINS_MAX), opt + 10.0)

            return int(max(BLOCK_MINS_MIN, min(BLOCK_MINS_MAX, round(opt / 5.0) * 5)))

    def learn_block_size(
        self,
        subject_id: int | None,
        actual_mins: float,
        completed_without_early_exit: bool,
    ) -> int:
        with self._lock:
            base_dir = self._ensure_loaded_locked()
            bounded_obs = float(max(BLOCK_MINS_MIN, min(BLOCK_MINS_MAX, actual_mins)))
            # Early exit pulls optimal block slightly downward; full completion reinforces observed length
            target_mins = bounded_obs if completed_without_early_exit else max(
                float(BLOCK_MINS_MIN), bounded_obs * 0.90
            )

            g_samples = int(self._block_state.get("global_samples", 0)) + 1
            g_alpha = max(0.05, 1.0 / min(g_samples, 20))
            g_prev = float(self._block_state.get("global_optimal_mins", 45.0))
            self._block_state["global_optimal_mins"] = (1 - g_alpha) * g_prev + g_alpha * target_mins
            self._block_state["global_samples"] = g_samples

            if subject_id is not None:
                sub_key = f"sub_{subject_id}"
                by_sub = self._block_state.setdefault("by_subject", {})
                entry = by_sub.get(sub_key, {"optimal_mins": g_prev, "samples": 0})
                n_s = int(entry.get("samples", 0)) + 1
                alpha = max(0.10, 1.0 / min(n_s, 10))
                prev_s = float(entry.get("optimal_mins", g_prev))
                entry["optimal_mins"] = (1 - alpha) * prev_s + alpha * target_mins
                entry["samples"] = n_s
                by_sub[sub_key] = entry

            atomic_joblib_save(self._block_state, self._artifact_paths(base_dir)["block"])
            updates = self._metadata.setdefault(
                "online_updates", {"model_a": 0, "model_b": 0, "model_c": 0, "model_d": 0}
            )
            updates["model_d"] = int(updates.get("model_d", 0)) + 1
            self._save_metadata_locked(base_dir)
            return self.predict_optimal_block_mins(subject_id)

    def predict_syllabus_slippage_risk(
        self,
        remaining_raw_hours: float,
        days_until_exam: int,
        subject_id: int | None = None,
        daily_capacity_hours: float | None = None,
    ) -> tuple[float, float, float]:
        """
        Model D Syllabus Slippage Risk:
        Applies Model B's personal time-estimation ratio to remaining syllabus hours and compares
        against predicted study capacity until exam to emit a calibrated probability in [0.02, 0.99].
        Returns `(slippage_probability, corrected_remaining_hours, predicted_capacity_hours)`.
        """
        ratio = self.predict_time_ratio(subject_id, "revision", 10)
        corrected_rem = round(max(0.0, remaining_raw_hours * ratio), 2)
        if corrected_rem <= 0.1:
            return 0.02, 0.0, round(max(0.5, float(days_until_exam)) * 1.4, 2)

        safe_days = max(0.5, float(days_until_exam))
        # Per-subject study share of predicted daily capacity (~45% when multiple courses active)
        per_day_share = (daily_capacity_hours * 0.45) if daily_capacity_hours else 1.4
        capacity = round(max(0.5, safe_days * per_day_share), 2)
        deficit = corrected_rem - capacity
        prob = 1.0 / (1.0 + math.exp(-0.55 * deficit))
        return round(max(0.02, min(0.99, prob)), 4), corrected_rem, capacity

    def get_metadata(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_loaded_locked()
            return dict(self._metadata)


_ENGINE_SINGLETON = OnlineMLEngine()


def get_ml_engine() -> OnlineMLEngine:
    return _ENGINE_SINGLETON


# ------------------------------------------------------------------
# High-Level DB + ML Orchestration Helpers
# ------------------------------------------------------------------
def get_beat_ai_today(
    db: Session, target_date: date | None = None
) -> BeatTheAITodayResponse:
    engine = get_ml_engine()
    today = target_date or date.today()
    feats, day_type, sched_hrs, is_holiday = extract_day_model_a_features(db, today)
    predicted_hrs = engine.predict_daily_study_hours(feats)

    # Sum logged Focus Timer sessions on target_date
    day_start = datetime.combine(today, datetime.min.time())
    day_end = day_start + timedelta(days=1)
    today_sessions = db.scalars(
        select(StudySession).where(
            StudySession.started_at >= day_start,
            StudySession.started_at < day_end,
        )
    ).all()
    logged_hrs = round(sum(s.actual_mins for s in today_sessions) / 60.0, 2)
    won_today = logged_hrs >= predicted_hrs and logged_hrs > 0.0

    # Keep today's DailyHabitSummary synced
    summary_row = db.scalars(
        select(DailyHabitSummary).where(DailyHabitSummary.summary_date == today)
    ).first()
    if summary_row is None:
        summary_row = DailyHabitSummary(
            summary_date=today,
            day_type=day_type,
            scheduled_class_hours=sched_hrs,
            total_study_hours=logged_hrs,
            predicted_study_hours=predicted_hrs,
            beat_ai_won=won_today,
            days_to_nearest_exam=int(feats["days_to_nearest_exam"]),
        )
        db.add(summary_row)
    else:
        summary_row.day_type = day_type
        summary_row.scheduled_class_hours = sched_hrs
        summary_row.total_study_hours = logged_hrs
        summary_row.predicted_study_hours = predicted_hrs
        summary_row.beat_ai_won = won_today
        summary_row.days_to_nearest_exam = int(feats["days_to_nearest_exam"])
    db.commit()

    # Load last 14 days history (ascending) & compute win streak
    hist_start = today - timedelta(days=13)
    hist_rows = db.scalars(
        select(DailyHabitSummary)
        .where(
            DailyHabitSummary.summary_date >= hist_start,
            DailyHabitSummary.summary_date <= today,
        )
        .order_by(DailyHabitSummary.summary_date.asc())
    ).all()

    streak = 0
    for row in reversed(hist_rows):
        if row.summary_date == today:
            if row.beat_ai_won:
                streak += 1
            continue
        if row.beat_ai_won:
            streak += 1
        else:
            break

    progress_pct = round(min(100.0, (logged_hrs / max(0.1, predicted_hrs)) * 100.0), 1)
    rem_hrs = round(max(0.0, predicted_hrs - logged_hrs), 2)
    rec_block = engine.predict_optimal_block_mins()

    if won_today:
        headline = f"You beat the AI! Logged {logged_hrs:.2f}h vs {predicted_hrs:.2f}h predicted."
    elif is_holiday or sched_hrs == 0.0:
        headline = f"Holiday Challenge: AI predicts {predicted_hrs:.2f} hrs today — beat it!"
    else:
        headline = f"AI predicts {predicted_hrs:.2f} hrs today — {rem_hrs:.2f} hrs left to beat it!"

    return BeatTheAITodayResponse(
        summary_date=today,
        day_type=day_type,
        is_holiday=is_holiday,
        scheduled_class_hours=sched_hrs,
        predicted_study_hours=predicted_hrs,
        logged_study_hours=logged_hrs,
        progress_pct=progress_pct,
        remaining_to_beat_hours=rem_hrs,
        beat_ai_won=won_today,
        win_streak=streak,
        recommended_block_mins=rec_block,
        headline=headline,
        history_14d=[
            DailyHabitHistoryPoint(
                summary_date=r.summary_date,
                day_type=r.day_type,
                scheduled_class_hours=r.scheduled_class_hours,
                predicted_study_hours=r.predicted_study_hours,
                total_study_hours=r.total_study_hours,
                beat_ai_won=r.beat_ai_won,
            )
            for r in hist_rows
        ],
    )


def rollover_day_and_learn_model_a(
    db: Session, summary_date: date | None = None
) -> dict[str, Any]:
    """Nightly Model A `learn_one()` update for `summary_date` (persists beat_ai_predictor.joblib)."""
    target = summary_date or date.today()
    engine = get_ml_engine()
    feats, day_type, sched_hrs, _is_hol = extract_day_model_a_features(db, target)
    pred_before = engine.predict_daily_study_hours(feats)

    day_start = datetime.combine(target, datetime.min.time())
    day_end = day_start + timedelta(days=1)
    sessions = db.scalars(
        select(StudySession).where(
            StudySession.started_at >= day_start,
            StudySession.started_at < day_end,
        )
    ).all()
    actual_hrs = round(sum(s.actual_mins for s in sessions) / 60.0, 2)

    pred_after = engine.learn_daily_study_hours(feats, actual_hrs)
    won = actual_hrs >= pred_before and actual_hrs > 0.0

    row = db.scalars(
        select(DailyHabitSummary).where(DailyHabitSummary.summary_date == target)
    ).first()
    if row is None:
        row = DailyHabitSummary(
            summary_date=target,
            day_type=day_type,
            scheduled_class_hours=sched_hrs,
            total_study_hours=actual_hrs,
            predicted_study_hours=pred_before,
            beat_ai_won=won,
            days_to_nearest_exam=int(feats["days_to_nearest_exam"]),
        )
        db.add(row)
    else:
        row.total_study_hours = actual_hrs
        row.predicted_study_hours = pred_before
        row.beat_ai_won = won
    db.commit()

    return {
        "summary_date": target.isoformat(),
        "actual_study_hours": actual_hrs,
        "predicted_before_learn": pred_before,
        "predicted_after_learn": pred_after,
        "beat_ai_won": won,
    }


def build_ml_insights(db: Session, target_date: date | None = None) -> MLInsightsResponse:
    engine = get_ml_engine()
    today = target_date or date.today()
    beat_ai = get_beat_ai_today(db, today)
    heatmap, hourly_curve, top_windows = engine.build_peak_focus_heatmap(
        classes_attended_today=int(round(beat_ai.scheduled_class_hours)),
        subject_difficulty=3,
    )

    enrolled_subjects = db.scalars(
        select(Subject)
        .options(joinedload(Subject.units).joinedload(SyllabusUnit.topics))
        .where(Subject.is_enrolled.is_(True))
        .order_by(Subject.code.asc())
    ).unique().all()

    subject_metrics = [
        SubjectMLMetric(
            subject_id=s.id,
            subject_code=s.code,
            subject_name=s.name,
            difficulty=s.difficulty,
            time_estimation_ratio=engine.predict_time_ratio(s.id, "revision", 10),
            sample_count=engine.get_time_sample_count(s.id),
            optimal_block_mins=engine.predict_optimal_block_mins(s.id, "revision"),
            crunch_mode_active=s.crunch_mode_active,
        )
        for s in enrolled_subjects
    ]

    # Slippage Risk for upcoming exams within 21 days
    horizon = today + timedelta(days=21)
    upcoming_exams = db.scalars(
        select(AcademicEvent)
        .where(
            AcademicEvent.event_type.in_(["exam", "viva", "practical"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.subject_id.is_not(None),
            AcademicEvent.event_date >= today,
            AcademicEvent.event_date <= horizon,
        )
        .order_by(AcademicEvent.event_date.asc())
    ).all()

    sub_by_id = {s.id: s for s in enrolled_subjects}
    slippage_risks: list[SlippageRiskMetric] = []
    for ev in upcoming_exams:
        sub = sub_by_id.get(ev.subject_id or -1)
        if sub is None:
            continue
        _tot, _done, comp_pct, _w_pct = compute_syllabus_completion(sub.units)
        rem_mins = sum(
            t.estimated_mins for u in sub.units for t in u.topics if not t.is_completed
        )
        rem_raw_hrs = round(rem_mins / 60.0, 2)
        days_left = max(0, (ev.event_date - today).days)
        prob, rem_corr_hrs, cap_hrs = engine.predict_syllabus_slippage_risk(
            remaining_raw_hours=rem_raw_hrs,
            days_until_exam=days_left,
            subject_id=sub.id,
            daily_capacity_hours=beat_ai.predicted_study_hours,
        )
        risk_pct = round(prob * 100.0, 1)
        level = (
            "critical"
            if risk_pct >= 75.0
            else ("high" if risk_pct >= 50.0 else ("moderate" if risk_pct >= 25.0 else "low"))
        )
        slippage_risks.append(
            SlippageRiskMetric(
                event_id=ev.id,
                exam_title=ev.title,
                exam_date=ev.event_date,
                days_until_exam=days_left,
                subject_id=sub.id,
                subject_code=sub.code,
                subject_name=sub.name,
                completion_pct=comp_pct,
                remaining_raw_hours=rem_raw_hrs,
                remaining_corrected_hours=rem_corr_hrs,
                predicted_capacity_hours=cap_hrs,
                slippage_risk_pct=risk_pct,
                risk_level=level,
            )
        )

    return MLInsightsResponse(
        beat_ai_today=beat_ai,
        peak_focus_heatmap=heatmap,
        hourly_focus_curve=hourly_curve,
        top_focus_windows=top_windows,
        subject_metrics=subject_metrics,
        slippage_risks=slippage_risks,
        model_metadata=engine.get_metadata(),
    )
