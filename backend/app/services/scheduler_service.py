"""Deterministic Load-Aware Adaptive Routine & Monthly Task Auto-Scheduler."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.routine import AcademicEvent, DailyScheduleBlock, MonthlyTask
from app.models.subject_hub import SyllabusTopic, SyllabusUnit
from app.models.timetable import Subject
from app.schemas.routine import (
    AdaptiveDayRoutineResponse,
    DailyScheduleBlockRead,
    MonthlyTaskRead,
)
from app.services.timetable_service import DAY_NAMES, get_day_timetable, get_or_create_profile

# Type aliases for Phase 4 online ML hooks (fallback to deterministic heuristics when unset)
TimeRatioFn = Callable[[int | None, str, int], float]
FocusProbFn = Callable[[int, int, int, int], float]
BlockSizeFn = Callable[[int | None, str], int]


def _t2m(t: time) -> int:
    return t.hour * 60 + t.minute


def _m2t(mins: int) -> time:
    clamped = max(0, min(23 * 60 + 59, int(mins)))
    return time(clamped // 60, clamped % 60)


@dataclass
class _Interval:
    start: int
    end: int

    @property
    def duration(self) -> int:
        return max(0, self.end - self.start)


def _subtract_interval(free_list: list[_Interval], busy: _Interval) -> list[_Interval]:
    out: list[_Interval] = []
    for seg in free_list:
        if busy.end <= seg.start or busy.start >= seg.end:
            out.append(seg)
        else:
            if seg.start < busy.start:
                out.append(_Interval(seg.start, busy.start))
            if busy.end < seg.end:
                out.append(_Interval(busy.end, seg.end))
    return [s for s in out if s.duration >= 15]


def _default_chronotype_focus_score(
    chronotype: str, hour_of_day: int, classes_today: int, difficulty: int, _dow: int
) -> float:
    """Deterministic chronotype preference curve in [0.25, 0.95] (upgraded by River Model C in Phase 4)."""
    if chronotype == "morning":
        base = 0.90 if 8 <= hour_of_day <= 12 else (0.70 if 15 <= hour_of_day <= 18 else 0.50)
    elif chronotype == "afternoon":
        base = 0.90 if 13 <= hour_of_day <= 18 else (0.72 if 10 <= hour_of_day <= 12 else 0.55)
    else:  # night
        base = 0.92 if 19 <= hour_of_day <= 23 else (0.72 if 15 <= hour_of_day <= 18 else 0.45)

    fatigue_penalty = min(0.20, classes_today * 0.03)
    diff_adj = -0.04 if (difficulty >= 4 and classes_today >= 4) else 0.0
    return max(0.20, min(0.98, base - fatigue_penalty + diff_adj))


def serialize_monthly_task(task: MonthlyTask, sub_map: dict[int, Subject]) -> MonthlyTaskRead:
    sub = sub_map.get(task.subject_id) if task.subject_id else None
    rem = round(max(0.0, task.estimated_hours - task.completed_hours), 2)
    return MonthlyTaskRead(
        id=task.id,
        title=task.title,
        subject_id=task.subject_id,
        subject_code=sub.code if sub else None,
        subject_name=sub.name if sub else None,
        unit_id=task.unit_id,
        estimated_hours=task.estimated_hours,
        remaining_hours=rem,
        deadline=task.deadline,
        cognitive_load=task.cognitive_load,
        task_type=task.task_type,
        status=task.status,
        completed_hours=task.completed_hours,
        crunch_boosted=bool(sub.crunch_mode_active) if sub else False,
        created_at=task.created_at,
    )


def serialize_block(block: DailyScheduleBlock, sub_map: dict[int, Subject]) -> DailyScheduleBlockRead:
    sub = sub_map.get(block.subject_id) if block.subject_id else None
    dur = max(0, _t2m(block.end_time) - _t2m(block.start_time))
    return DailyScheduleBlockRead(
        id=block.id,
        schedule_date=block.schedule_date,
        start_time=block.start_time,
        end_time=block.end_time,
        duration_mins=dur,
        block_type=block.block_type,
        title=block.title,
        task_id=block.task_id,
        subject_id=block.subject_id,
        subject_code=sub.code if sub else None,
        hackathon_id=block.hackathon_id,
        status=block.status,
        notes=block.notes,
    )


def list_monthly_tasks(db: Session, include_done: bool = True) -> list[MonthlyTaskRead]:
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    stmt = select(MonthlyTask).order_by(MonthlyTask.deadline.asc(), MonthlyTask.id.asc())
    if not include_done:
        stmt = stmt.where(MonthlyTask.status != "done")
    rows = db.scalars(stmt).all()
    return [serialize_monthly_task(t, subs) for t in rows]


def _task_priority_score(
    task: MonthlyTask,
    target_date: date,
    day_weight: Literal["Free", "Light", "Moderate", "Heavy"],
    sub_map: dict[int, Subject],
    exam_days_by_subject: dict[int, int],
) -> float:
    sub = sub_map.get(task.subject_id) if task.subject_id else None
    days_left = (task.deadline - target_date).days

    score = 35.0 / max(0.5, days_left + 1.5)
    if days_left <= 0:
        score += 55.0
    elif days_left <= 2:
        score += 35.0

    # Exam Crunch Mode deterministic priority boost over non-urgent monthly tasks
    if sub and sub.crunch_mode_active:
        score += 110.0
        if task.task_type == "pyq_practice":
            score += 25.0
    elif task.subject_id and task.subject_id in exam_days_by_subject:
        d_exam = exam_days_by_subject[task.subject_id]
        if 0 <= d_exam <= 14:
            score += 50.0 * (1.0 - d_exam / 15.0)

    # Cognitive load matching to day weight
    if day_weight in ("Free", "Light") and task.cognitive_load == "heavy":
        score += 15.0
    elif day_weight == "Heavy":
        if task.cognitive_load == "light":
            score += 18.0
        elif task.cognitive_load == "heavy" and days_left > 1:
            score -= 80.0

    return score


def generate_day_schedule(
    db: Session,
    target_date: date,
    preserve_locked: bool = True,
    allocated_task_mins_tracker: dict[int, float] | None = None,
    time_ratio_fn: TimeRatioFn | None = None,
    focus_prob_fn: FocusProbFn | None = None,
    block_size_fn: BlockSizeFn | None = None,
) -> AdaptiveDayRoutineResponse:
    """
    Deterministically generate a day's adaptive schedule:
    1. Lock active classes/labs & configured mess/meal windows & sleep buffers.
    2. Detect 45–135 min campus gaps between classes -> assign lightweight micro-tasks.
    3. Heavy days -> protect recovery time + max 1 low-friction task.
    4. Light/Free days -> allocate 2–3 deep-work blocks ordered by Crunch Mode, urgency, and chronotype/ML focus.
    """
    profile = get_or_create_profile(db)
    day_tt = get_day_timetable(db, target_date)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}

    # Wire Phase 4 River Online ML hooks (Models B, C, D) seamlessly when overrides aren't injected
    if time_ratio_fn is None or focus_prob_fn is None or block_size_fn is None:
        from app.ml.engine import get_ml_engine

        ml_engine = get_ml_engine()
        if time_ratio_fn is None:
            time_ratio_fn = ml_engine.predict_time_ratio
        if focus_prob_fn is None:
            def _blended_focus(h: int, cls_cnt: int, diff: int, dow: int) -> float:
                ml_p = ml_engine.predict_focus_probability(h, cls_cnt, diff, dow)
                chrono_p = _default_chronotype_focus_score(
                    profile.chronotype, h, cls_cnt, diff, dow
                )
                return round(0.65 * ml_p + 0.35 * chrono_p, 4)

            focus_prob_fn = _blended_focus
        if block_size_fn is None:
            def _adaptive_block(sub_id: int | None, t_type: str) -> int:
                opt = ml_engine.predict_optimal_block_mins(sub_id, t_type)
                return min(60, opt) if day_tt.day_weight == "Heavy" else opt

            block_size_fn = _adaptive_block

    # Upcoming exams within 14 days for priority awareness
    upcoming_exams = db.scalars(
        select(AcademicEvent).where(
            AcademicEvent.event_type.in_(["exam", "practical", "viva"]),
            AcademicEvent.is_completed.is_(False),
            AcademicEvent.event_date >= target_date,
            AcademicEvent.event_date <= target_date + timedelta(days=14),
        )
    ).all()
    exam_days_by_subject: dict[int, int] = {}
    for ev in upcoming_exams:
        if ev.subject_id:
            d_until = (ev.event_date - target_date).days
            if ev.subject_id not in exam_days_by_subject or d_until < exam_days_by_subject[ev.subject_id]:
                exam_days_by_subject[ev.subject_id] = d_until

    # Preserve completed or hackathon_prep blocks if requested; replace planned auto-blocks
    existing_blocks = db.scalars(
        select(DailyScheduleBlock).where(DailyScheduleBlock.schedule_date == target_date)
    ).all()
    preserved_blocks: list[DailyScheduleBlock] = []
    for b in existing_blocks:
        if preserve_locked and (b.status == "completed" or b.block_type == "hackathon_prep"):
            preserved_blocks.append(b)
        else:
            db.delete(b)
    db.flush()

    # Determine waking day window
    wake_mins = _t2m(day_tt.wake_up.recommended_wake_up_time)
    active_slots = [s for s in day_tt.slots if s.status != "cancelled"]
    first_class_mins = min((_t2m(s.start_time) for s in active_slots), default=None)
    day_start = min(wake_mins + 20, first_class_mins) if first_class_mins is not None else wake_mins + 20
    day_end = (
        22 * 60 + 30
        if profile.chronotype == "morning"
        else (23 * 60 + 15 if profile.chronotype == "afternoon" else 23 * 60 + 45)
    )
    if active_slots:
        day_end = max(day_end, max(_t2m(s.end_time) for s in active_slots) + 60)
        day_end = min(23 * 60 + 55, day_end)

    free_segments: list[_Interval] = [_Interval(day_start, day_end)]
    new_blocks: list[DailyScheduleBlock] = []

    # Subtract preserved blocks first
    for pb in preserved_blocks:
        free_segments = _subtract_interval(
            free_segments, _Interval(_t2m(pb.start_time), _t2m(pb.end_time))
        )

    # 1. Lock Active Classes / Labs
    class_intervals: list[_Interval] = []
    for sl in active_slots:
        s_m = _t2m(sl.start_time)
        e_m = _t2m(sl.end_time)
        class_intervals.append(_Interval(s_m, e_m))
        free_segments = _subtract_interval(free_segments, _Interval(s_m, e_m))
        new_blocks.append(
            DailyScheduleBlock(
                schedule_date=target_date,
                start_time=sl.start_time,
                end_time=sl.end_time,
                block_type="class",
                title=f"{sl.subject_code} — {sl.subject_name} ({sl.slot_type.title()})",
                subject_id=sl.subject_id,
                status="planned",
                notes=sl.room or sl.override_note,
            )
        )

    # 2. Lock Fixed Mess / Meal Windows (trimming around hard classes so classes always win)
    for mw in profile.mess_meal_windows or []:
        try:
            sh, sm = [int(x) for x in str(mw["start"]).split(":")[:2]]
            eh, em = [int(x) for x in str(mw["end"]).split(":")[:2]]
        except (KeyError, ValueError):
            continue
        m_start = sh * 60 + sm
        m_end = eh * 60 + em
        if m_end <= m_start:
            continue

        # Intersect meal window with current free_segments (plus pre-wake breakfast if needed)
        candidate_meals: list[_Interval] = [_Interval(m_start, m_end)]
        for ci in class_intervals:
            candidate_meals = _subtract_interval(candidate_meals, ci)
        for pb in preserved_blocks:
            candidate_meals = _subtract_interval(
                candidate_meals, _Interval(_t2m(pb.start_time), _t2m(pb.end_time))
            )

        if candidate_meals:
            best_meal = max(candidate_meals, key=lambda seg: seg.duration)
            if best_meal.duration >= 20:
                free_segments = _subtract_interval(free_segments, best_meal)
                meal_label = str(mw.get("meal", "Meal")).title()
                new_blocks.append(
                    DailyScheduleBlock(
                        schedule_date=target_date,
                        start_time=_m2t(best_meal.start),
                        end_time=_m2t(best_meal.end),
                        block_type="meal",
                        title=f"Mess / Meal: {meal_label}",
                        status="planned",
                    )
                )

    # Fetch pending MonthlyTask pool
    tracker = allocated_task_mins_tracker if allocated_task_mins_tracker is not None else {}
    raw_tasks = db.scalars(
        select(MonthlyTask).where(MonthlyTask.status != "done")
    ).all()

    def _effective_remaining_mins(t: MonthlyTask, ref_hour: int = 10) -> float:
        base_rem_mins = max(0.0, (t.estimated_hours - t.completed_hours) * 60.0)
        ratio = time_ratio_fn(t.subject_id, t.task_type, ref_hour) if time_ratio_fn else 1.0
        corrected = base_rem_mins * max(0.5, min(2.5, ratio))
        already_sliced = tracker.get(t.id, 0.0)
        return max(0.0, corrected - already_sliced)

    # 3. Detect Campus Gaps (45–135 min breaks between classes) -> Assign Lightweight Micro-Tasks
    campus_gaps_detected = 0
    if len(class_intervals) >= 2:
        first_c_start = min(ci.start for ci in class_intervals)
        last_c_end = max(ci.end for ci in class_intervals)

        gap_candidates = [
            seg
            for seg in list(free_segments)
            if seg.start >= first_c_start and seg.end <= last_c_end and 45 <= seg.duration <= 135
        ]

        for gap in gap_candidates:
            campus_gaps_detected += 1
            micro_dur = min(45, gap.duration - 10)
            if micro_dur < 25:
                continue

            # Pick a light/micro task or high-PYQ quick flashcard review
            micro_tasks = [
                t
                for t in raw_tasks
                if _effective_remaining_mins(t, gap.start // 60) >= 15
                and (t.cognitive_load == "light" or t.task_type == "micro")
            ]
            micro_tasks.sort(
                key=lambda t: _task_priority_score(
                    t, target_date, day_tt.day_weight, subs, exam_days_by_subject
                ),
                reverse=True,
            )

            g_start = gap.start + 5
            g_end = g_start + micro_dur
            used_seg = _Interval(g_start, g_end)
            free_segments = _subtract_interval(free_segments, used_seg)

            if micro_tasks:
                chosen = micro_tasks[0]
                actual_dur = int(min(micro_dur, max(20, _effective_remaining_mins(chosen, g_start // 60))))
                used_seg = _Interval(g_start, g_start + actual_dur)
                tracker[chosen.id] = tracker.get(chosen.id, 0.0) + actual_dur
                new_blocks.append(
                    DailyScheduleBlock(
                        schedule_date=target_date,
                        start_time=_m2t(used_seg.start),
                        end_time=_m2t(used_seg.end),
                        block_type="task",
                        title=f"Campus Gap Micro-Task: {chosen.title}",
                        task_id=chosen.id,
                        subject_id=chosen.subject_id,
                        status="planned",
                        notes="1–2 hr campus break micro-session",
                    )
                )
            else:
                # Fallback: pick an enrolled subject with pending syllabus topics for quick flashcard review
                crunch_or_enrolled = [
                    s for s in subs.values() if s.is_enrolled
                ]
                crunch_or_enrolled.sort(key=lambda s: (not s.crunch_mode_active, s.id))
                target_sub = crunch_or_enrolled[0] if crunch_or_enrolled else None
                label = (
                    f"Campus Gap Quick Notes: {target_sub.code} Flashcards"
                    if target_sub
                    else "Campus Gap Lecture Notes Review"
                )
                new_blocks.append(
                    DailyScheduleBlock(
                        schedule_date=target_date,
                        start_time=_m2t(used_seg.start),
                        end_time=_m2t(used_seg.end),
                        block_type="study",
                        title=label,
                        subject_id=target_sub.id if target_sub else None,
                        status="planned",
                        notes="Lightweight campus break micro-review",
                    )
                )

    # 4. Heavy Day Protection: explicitly schedule a post-class Recovery block
    day_weight = day_tt.day_weight
    if day_weight == "Heavy" and class_intervals:
        last_class_end = max(ci.end for ci in class_intervals)
        post_class_segs = [s for s in free_segments if s.end > last_class_end and s.duration >= 40]
        if post_class_segs:
            rec_seg = post_class_segs[0]
            rec_start = max(rec_seg.start, last_class_end)
            rec_end = min(rec_seg.end, rec_start + 50)
            if rec_end - rec_start >= 30:
                rec_iv = _Interval(rec_start, rec_end)
                free_segments = _subtract_interval(free_segments, rec_iv)
                new_blocks.append(
                    DailyScheduleBlock(
                        schedule_date=target_date,
                        start_time=_m2t(rec_iv.start),
                        end_time=_m2t(rec_iv.end),
                        block_type="recovery",
                        title="Protected Post-Lab / Heavy Day Recovery",
                        status="planned",
                        notes="Heavy day load protection — zero cognitive demand",
                    )
                )

    # 5. Allocate Deep-Work / Task Blocks based on Day-Weight
    max_task_blocks = 1 if day_weight == "Heavy" else (2 if day_weight == "Moderate" else 3)
    default_block_mins = 50 if day_weight == "Heavy" else (75 if day_weight == "Moderate" else 90)
    classes_count = len(active_slots)

    def _window_focus_rank(seg: _Interval, diff: int = 3) -> float:
        mid_hour = ((seg.start + seg.end) // 2) // 60
        if focus_prob_fn is not None:
            return focus_prob_fn(mid_hour, classes_count, diff, target_date.weekday())
        return _default_chronotype_focus_score(
            profile.chronotype, mid_hour, classes_count, diff, target_date.weekday()
        )

    blocks_scheduled = 0
    while blocks_scheduled < max_task_blocks:
        usable_segs = [s for s in free_segments if s.duration >= 40]
        if not usable_segs:
            break

        # Filter eligible tasks
        eligible_tasks: list[MonthlyTask] = []
        for t in raw_tasks:
            if _effective_remaining_mins(t) < 20:
                continue
            days_left = (t.deadline - target_date).days
            if day_weight == "Heavy" and t.cognitive_load == "heavy" and days_left > 1:
                continue
            eligible_tasks.append(t)

        eligible_tasks.sort(
            key=lambda t: _task_priority_score(
                t, target_date, day_weight, subs, exam_days_by_subject
            ),
            reverse=True,
        )

        if eligible_tasks:
            chosen_task = eligible_tasks[0]
            sub = subs.get(chosen_task.subject_id) if chosen_task.subject_id else None
            diff = sub.difficulty if sub else 3

            # Rank candidate free windows by ML/chronotype focus probability
            usable_segs.sort(key=lambda seg: _window_focus_rank(seg, diff), reverse=True)
            best_seg = usable_segs[0]

            opt_len = (
                block_size_fn(chosen_task.subject_id, chosen_task.task_type)
                if block_size_fn
                else default_block_mins
            )
            rem_mins = _effective_remaining_mins(chosen_task, best_seg.start // 60)
            alloc_mins = int(min(best_seg.duration, opt_len, max(35, rem_mins)))
            if alloc_mins < 30:
                break

            b_start = best_seg.start
            b_end = b_start + alloc_mins
            # Reserve block + 15 min breather buffer so deep-work blocks never sit back-to-back
            reserve_end = min(best_seg.end, b_end + 15)
            free_segments = _subtract_interval(free_segments, _Interval(b_start, reserve_end))
            tracker[chosen_task.id] = tracker.get(chosen_task.id, 0.0) + alloc_mins

            prefix = "[CRUNCH] " if (sub and sub.crunch_mode_active) else ""
            focus_p = round(_window_focus_rank(best_seg, diff) * 100)
            new_blocks.append(
                DailyScheduleBlock(
                    schedule_date=target_date,
                    start_time=_m2t(b_start),
                    end_time=_m2t(b_end),
                    block_type="task",
                    title=f"{prefix}{chosen_task.title}",
                    task_id=chosen_task.id,
                    subject_id=chosen_task.subject_id,
                    status="planned",
                    notes=f"Load: {chosen_task.cognitive_load} · Focus fit: {focus_p}%",
                )
            )
            blocks_scheduled += 1
        else:
            # If no monthly tasks remain on a Light/Free day, schedule high-PYQ syllabus study block
            if day_weight not in ("Free", "Light"):
                break
            pending_topics = db.scalars(
                select(SyllabusTopic)
                .join(SyllabusUnit, SyllabusTopic.unit_id == SyllabusUnit.id)
                .join(Subject, SyllabusUnit.subject_id == Subject.id)
                .options(joinedload(SyllabusTopic.unit))
                .where(
                    Subject.is_enrolled.is_(True),
                    SyllabusTopic.is_completed.is_(False),
                )
            ).all()
            if not pending_topics:
                break

            # Prioritize crunch subjects and high_pyq topics
            weight_rank = {"high_pyq": 0, "medium": 1, "low": 2}
            pending_topics.sort(
                key=lambda tp: (
                    not subs[tp.unit.subject_id].crunch_mode_active,
                    weight_rank.get(tp.exam_weight, 1),
                    tp.id,
                )
            )
            chosen_tp = pending_topics[blocks_scheduled % len(pending_topics)]
            sub = subs[chosen_tp.unit.subject_id]
            usable_segs.sort(key=lambda seg: _window_focus_rank(seg, sub.difficulty), reverse=True)
            best_seg = usable_segs[0]
            alloc_mins = min(best_seg.duration, 75)
            if alloc_mins < 35:
                break

            b_start = best_seg.start
            b_end = b_start + alloc_mins
            free_segments = _subtract_interval(
                free_segments, _Interval(b_start, min(best_seg.end, b_end + 15))
            )
            new_blocks.append(
                DailyScheduleBlock(
                    schedule_date=target_date,
                    start_time=_m2t(b_start),
                    end_time=_m2t(b_end),
                    block_type="study",
                    title=f"Deep Study ({sub.code}): {chosen_tp.title}",
                    subject_id=sub.id,
                    status="planned",
                    notes=f"Syllabus {chosen_tp.exam_weight.upper()} topic",
                )
            )
            blocks_scheduled += 1

    db.add_all(new_blocks)
    db.commit()
    return get_day_routine(db, target_date, auto_generate_if_empty=False, campus_gaps_override=campus_gaps_detected)


def get_day_routine(
    db: Session,
    target_date: date,
    auto_generate_if_empty: bool = True,
    campus_gaps_override: int | None = None,
) -> AdaptiveDayRoutineResponse:
    blocks = db.scalars(
        select(DailyScheduleBlock)
        .where(DailyScheduleBlock.schedule_date == target_date)
        .order_by(DailyScheduleBlock.start_time.asc(), DailyScheduleBlock.id.asc())
    ).all()

    if not blocks and auto_generate_if_empty:
        return generate_day_schedule(db, target_date)

    day_tt = get_day_timetable(db, target_date)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    crunch_codes = sorted(s.code for s in subs.values() if s.is_enrolled and s.crunch_mode_active)

    serialized = [serialize_block(b, subs) for b in blocks]
    study_mins = sum(
        b.duration_mins
        for b in serialized
        if b.block_type in ("study", "task", "hackathon_prep") and b.status != "skipped"
    )
    gaps_count = (
        campus_gaps_override
        if campus_gaps_override is not None
        else sum(1 for b in serialized if b.notes and "campus break" in b.notes.lower())
    )

    return AdaptiveDayRoutineResponse(
        schedule_date=target_date,
        day_name=DAY_NAMES[target_date.weekday()],
        is_holiday=day_tt.is_holiday,
        holiday_reason=day_tt.holiday_reason,
        day_weight=day_tt.day_weight,
        scheduled_class_hours=day_tt.active_class_hours,
        planned_study_hours=round(study_mins / 60.0, 2),
        recommended_wake_up_time=day_tt.wake_up.recommended_wake_up_time,
        crunch_active_subjects=crunch_codes,
        campus_gaps_detected=gaps_count,
        blocks=serialized,
    )


def generate_week_schedule(
    db: Session, start_date: date | None = None
) -> list[AdaptiveDayRoutineResponse]:
    anchor = start_date or date.today()
    tracker: dict[int, float] = {}
    results: list[AdaptiveDayRoutineResponse] = []
    for offset in range(7):
        day = anchor + timedelta(days=offset)
        results.append(
            generate_day_schedule(
                db,
                target_date=day,
                preserve_locked=True,
                allocated_task_mins_tracker=tracker,
            )
        )
    return results


def move_schedule_block(
    db: Session,
    block_id: int,
    target_date: date,
    preferred_window: Literal["morning", "afternoon", "evening", "auto"] = "auto",
) -> DailyScheduleBlockRead:
    """
    Deterministically relocate a study/task/hackathon_prep block to a non-overlapping free window
    on `target_date`. Designed both for direct UI use and Phase 3 Agno ReschedulerAgent tool binding.
    """
    block = db.get(DailyScheduleBlock, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="Schedule block not found")

    if block.block_type in ("class", "meal"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot move fixed {block.block_type} block directly; use a Schedule Override for classes.",
        )

    duration = max(30, _t2m(block.end_time) - _t2m(block.start_time))

    # Ensure target_date has its baseline classes/meals populated first
    target_routine = get_day_routine(db, target_date, auto_generate_if_empty=True)
    day_tt = get_day_timetable(db, target_date)
    profile = get_or_create_profile(db)

    wake_m = _t2m(day_tt.wake_up.recommended_wake_up_time) + 15
    window_bounds = {
        "morning": (max(wake_m, 7 * 60), 12 * 60 + 45),
        "afternoon": (13 * 60, 18 * 60),
        "evening": (18 * 60, 23 * 60 + 30),
        "auto": (wake_m, 23 * 60 + 30),
    }
    w_start, w_end = window_bounds.get(preferred_window, (wake_m, 23 * 60 + 30))

    free_list = [_Interval(w_start, w_end)]
    existing_target_blocks = db.scalars(
        select(DailyScheduleBlock).where(
            DailyScheduleBlock.schedule_date == target_date,
            DailyScheduleBlock.id != block.id,
            DailyScheduleBlock.status != "moved",
        )
    ).all()
    for eb in existing_target_blocks:
        free_list = _subtract_interval(free_list, _Interval(_t2m(eb.start_time), _t2m(eb.end_time)))

    fit_segs = [s for s in free_list if s.duration >= duration]
    # Fallback to full waking day if preferred sub-window is full
    if not fit_segs and preferred_window != "auto":
        full_free = [_Interval(wake_m, 23 * 60 + 30)]
        for eb in existing_target_blocks:
            full_free = _subtract_interval(
                full_free, _Interval(_t2m(eb.start_time), _t2m(eb.end_time))
            )
        fit_segs = [s for s in full_free if s.duration >= duration]

    if not fit_segs:
        raise HTTPException(
            status_code=409,
            detail=f"No {duration}-minute conflict-free window available on {target_date.isoformat()} ({target_routine.day_weight} day).",
        )

    fit_segs.sort(
        key=lambda s: _default_chronotype_focus_score(
            profile.chronotype,
            ((s.start + s.end) // 2) // 60,
            len(day_tt.slots),
            3,
            target_date.weekday(),
        ),
        reverse=True,
    )
    chosen_seg = fit_segs[0]

    block.schedule_date = target_date
    block.start_time = _m2t(chosen_seg.start)
    block.end_time = _m2t(chosen_seg.start + duration)
    block.status = "planned"
    block.notes = f"Moved to {target_date.isoformat()} ({preferred_window})"
    db.commit()
    db.refresh(block)

    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    return serialize_block(block, subs)


def clear_future_planned_blocks_and_rebalance(
    db: Session, start_date: date | None = None
) -> list[AdaptiveDayRoutineResponse]:
    anchor = start_date or date.today()
    end = anchor + timedelta(days=6)
    db.execute(
        delete(DailyScheduleBlock).where(
            DailyScheduleBlock.schedule_date >= anchor,
            DailyScheduleBlock.schedule_date <= end,
            DailyScheduleBlock.status != "completed",
            DailyScheduleBlock.block_type != "hackathon_prep",
        )
    )
    db.commit()
    return generate_week_schedule(db, anchor)
