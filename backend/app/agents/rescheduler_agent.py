"""Conversational Natural-Language Rescheduler Agno Agent with deterministic DB tools."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.agents.base import RunnerOverride, run_agent_with_fallback
from app.schemas.agents import (
    RescheduleChatRequest,
    RescheduleChatResponse,
    ToolActionLog,
)
from app.services.scheduler_service import (
    clear_future_planned_blocks_and_rebalance,
    get_day_routine,
    move_schedule_block,
)
from app.services.timetable_service import DAY_NAMES


def run_rescheduler_chat(
    db: Session,
    request: RescheduleChatRequest,
    runner_override: RunnerOverride | None = None,
) -> RescheduleChatResponse:
    """
    Execute a natural-language rescheduling command using an Agno Agent equipped with
    deterministic Python tools (`get_day_schedule`, `move_task_block`, `rebalance_week`).
    All DB mutations happen strictly inside validated backend service functions.
    """
    ref_date = request.reference_date or date.today()
    actions_executed: list[ToolActionLog] = []
    affected_dates: set[str] = set()

    def get_day_schedule(date_str: str) -> str:
        """Fetch all scheduled blocks (class, meal, study, task, recovery) for an ISO date YYYY-MM-DD."""
        try:
            target = date.fromisoformat(date_str.strip())
        except ValueError:
            return json.dumps({"error": f"Invalid ISO date: {date_str}"})

        routine = get_day_routine(db, target, auto_generate_if_empty=True)
        affected_dates.add(target.isoformat())
        blocks_compact = [
            {
                "block_id": b.id,
                "start": b.start_time.strftime("%H:%M"),
                "end": b.end_time.strftime("%H:%M"),
                "type": b.block_type,
                "title": b.title,
                "subject_code": b.subject_code,
                "status": b.status,
                "movable": b.block_type not in ("class", "meal"),
            }
            for b in routine.blocks
        ]
        summary = f"Loaded {len(blocks_compact)} blocks for {target.isoformat()} ({routine.day_weight} day)."
        actions_executed.append(
            ToolActionLog(
                tool_name="get_day_schedule",
                arguments={"date_str": target.isoformat()},
                result_summary=summary,
            )
        )
        return json.dumps(
            {
                "date": target.isoformat(),
                "day_name": routine.day_name,
                "day_weight": routine.day_weight,
                "blocks": blocks_compact,
            }
        )

    def move_task_block(
        block_id: int,
        target_date_str: str,
        preferred_window: str = "auto",
    ) -> str:
        """Move a movable study/task/recovery block (by block_id) to target_date_str (YYYY-MM-DD) in a conflict-free window ('morning'|'afternoon'|'evening'|'auto')."""
        try:
            target = date.fromisoformat(target_date_str.strip())
        except ValueError:
            return json.dumps({"error": f"Invalid ISO date: {target_date_str}"})

        pref_clean = preferred_window.strip().lower()
        window: Literal["morning", "afternoon", "evening", "auto"] = (
            pref_clean  # type: ignore[assignment]
            if pref_clean in ("morning", "afternoon", "evening", "auto")
            else "auto"
        )

        try:
            moved = move_schedule_block(
                db,
                block_id=int(block_id),
                target_date=target,
                preferred_window=window,
            )
        except HTTPException as exc:
            err_msg = str(exc.detail)
            actions_executed.append(
                ToolActionLog(
                    tool_name="move_task_block",
                    arguments={
                        "block_id": int(block_id),
                        "target_date_str": target.isoformat(),
                        "preferred_window": window,
                    },
                    result_summary=f"Rejected: {err_msg}",
                )
            )
            return json.dumps({"error": err_msg})

        affected_dates.add(target.isoformat())
        summary = (
            f"Moved '{moved.title}' (#{moved.id}) to {moved.schedule_date.isoformat()} "
            f"{moved.start_time.strftime('%H:%M')}-{moved.end_time.strftime('%H:%M')}."
        )
        actions_executed.append(
            ToolActionLog(
                tool_name="move_task_block",
                arguments={
                    "block_id": int(block_id),
                    "target_date_str": target.isoformat(),
                    "preferred_window": window,
                },
                result_summary=summary,
            )
        )
        return json.dumps(
            {
                "moved": True,
                "block_id": moved.id,
                "title": moved.title,
                "schedule_date": moved.schedule_date.isoformat(),
                "start": moved.start_time.strftime("%H:%M"),
                "end": moved.end_time.strftime("%H:%M"),
            }
        )

    def rebalance_week(start_date_str: str) -> str:
        """Deterministically clear future planned auto-blocks and rebalance the next 7 days starting from start_date_str (YYYY-MM-DD)."""
        try:
            start_d = date.fromisoformat(start_date_str.strip())
        except ValueError:
            return json.dumps({"error": f"Invalid ISO date: {start_date_str}"})

        routines = clear_future_planned_blocks_and_rebalance(db, start_date=start_d)
        for r in routines:
            affected_dates.add(r.schedule_date.isoformat())
        summary = f"Rebalanced {len(routines)} days starting {start_d.isoformat()}."
        actions_executed.append(
            ToolActionLog(
                tool_name="rebalance_week",
                arguments={"start_date_str": start_d.isoformat()},
                result_summary=summary,
            )
        )
        return json.dumps(
            {
                "rebalanced_days": len(routines),
                "days": [
                    {
                        "date": r.schedule_date.isoformat(),
                        "day_weight": r.day_weight,
                        "planned_study_hours": r.planned_study_hours,
                    }
                    for r in routines
                ],
            }
        )

    calendar_table = "\n".join(
        f"- {(ref_date + timedelta(days=i)).isoformat()} = {DAY_NAMES[(ref_date + timedelta(days=i)).weekday()]}"
        + (" (TODAY)" if i == 0 else "")
        for i in range(8)
    )

    instructions = [
        "You are Student OS's natural-language schedule assistant.",
        "Always inspect the relevant day's schedule with `get_day_schedule` before calling `move_task_block` so you pass a real movable `block_id`.",
        "Never attempt to move fixed `class` or `meal` blocks. If the user asks to cancel/move a lecture, politely advise using Notice Quick-Drop.",
        "Summarize the exact changes you executed with updated dates and HH:MM times in a concise, reassuring tone.",
        f"Reference Date (today): {ref_date.isoformat()} ({DAY_NAMES[ref_date.weekday()]})\nUpcoming 7-Day Lookup:\n{calendar_table}",
    ]

    reply, model_used = run_agent_with_fallback(
        name="ReschedulerAgent",
        description="Relocates study blocks and rebalances the week using deterministic backend tools.",
        instructions=instructions,
        prompt=request.message.strip(),
        tools=[get_day_schedule, move_task_block, rebalance_week],
        session_id=request.session_id,
        add_history_to_context=True,
        num_history_runs=5,
        runner_override=runner_override,
    )

    sorted_dates = sorted(affected_dates)
    updated_routines = [
        get_day_routine(db, date.fromisoformat(ds), auto_generate_if_empty=False)
        for ds in sorted_dates
    ]

    return RescheduleChatResponse(
        reply=str(reply),
        model_used=model_used,
        session_id=request.session_id,
        actions_executed=actions_executed,
        affected_dates=sorted_dates,
        updated_routines=updated_routines,
    )
