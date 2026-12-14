"""Deterministic Dynamic Wake-Up & Circadian Sleep Anchor Calculator."""

from __future__ import annotations

from datetime import date, time

from app.schemas.timetable import WakeUpCalculation


def _time_to_mins(t: time) -> int:
    return t.hour * 60 + t.minute


def _mins_to_time(total_mins: int) -> time:
    clamped = max(0, min(23 * 60 + 59, total_mins))
    return time(hour=clamped // 60, minute=clamped % 60)


def compute_wake_up_time(
    target_date: date,
    active_class_starts: list[time],
    prep_buffer_mins: int,
    sleep_anchor_cap_time: time | None,
    is_holiday: bool = False,
) -> WakeUpCalculation:
    """
    Deterministically compute recommended wake-up time for a given date:
      recommended_wake_up = first_class_start - prep_buffer_mins
    capped by sleep_anchor_cap_time (if configured) to protect circadian rhythm.
    """
    default_free_wake = sleep_anchor_cap_time or time(8, 30)

    if is_holiday or not active_class_starts:
        reason = (
            f"Holiday — anchored at {default_free_wake.strftime('%H:%M')} to protect circadian rhythm."
            if is_holiday
            else f"No scheduled classes — anchored at {default_free_wake.strftime('%H:%M')}."
        )
        return WakeUpCalculation(
            target_date=target_date,
            is_holiday=is_holiday,
            has_classes=False,
            first_class_time=None,
            prep_buffer_mins=prep_buffer_mins,
            sleep_anchor_cap_time=sleep_anchor_cap_time,
            raw_wake_up_time=None,
            recommended_wake_up_time=default_free_wake,
            capped_by_sleep_anchor=sleep_anchor_cap_time is not None,
            explanation=reason,
        )

    first_class = min(active_class_starts)
    raw_mins = max(0, _time_to_mins(first_class) - max(0, prep_buffer_mins))
    raw_wake = _mins_to_time(raw_mins)

    capped = False
    recommended = raw_wake
    if sleep_anchor_cap_time is not None and _time_to_mins(raw_wake) > _time_to_mins(
        sleep_anchor_cap_time
    ):
        recommended = sleep_anchor_cap_time
        capped = True

    if capped and sleep_anchor_cap_time is not None:
        explanation = (
            f"First class at {first_class.strftime('%H:%M')} (raw wake-up {raw_wake.strftime('%H:%M')}), "
            f"capped at sleep anchor {sleep_anchor_cap_time.strftime('%H:%M')}."
        )
    else:
        explanation = (
            f"First class at {first_class.strftime('%H:%M')} minus {prep_buffer_mins} min prep/commute buffer."
        )

    return WakeUpCalculation(
        target_date=target_date,
        is_holiday=False,
        has_classes=True,
        first_class_time=first_class,
        prep_buffer_mins=prep_buffer_mins,
        sleep_anchor_cap_time=sleep_anchor_cap_time,
        raw_wake_up_time=raw_wake,
        recommended_wake_up_time=recommended,
        capped_by_sleep_anchor=capped,
        explanation=explanation,
    )
