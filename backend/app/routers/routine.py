"""Adaptive Daily Routine, Auto-Scheduler, Block Relocation, and Monthly Task Pool Routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.routine import DailyScheduleBlock, MonthlyTask
from app.models.timetable import Subject
from app.schemas.routine import (
    AdaptiveDayRoutineResponse,
    DailyScheduleBlockRead,
    DailyScheduleBlockUpdate,
    MonthlyTaskCreate,
    MonthlyTaskRead,
    MonthlyTaskUpdate,
    MoveBlockRequest,
)
from app.services.scheduler_service import (
    clear_future_planned_blocks_and_rebalance,
    generate_day_schedule,
    generate_week_schedule,
    get_day_routine,
    list_monthly_tasks,
    move_schedule_block,
    serialize_block,
    serialize_monthly_task,
)

router = APIRouter(prefix="/api/routine", tags=["routine"])


@router.get("/day/{target_date}", response_model=AdaptiveDayRoutineResponse)
def read_day_routine(
    target_date: date,
    auto_generate: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> AdaptiveDayRoutineResponse:
    return get_day_routine(db, target_date, auto_generate_if_empty=auto_generate)


@router.post("/generate/{target_date}", response_model=AdaptiveDayRoutineResponse)
def trigger_day_generation(
    target_date: date,
    preserve_locked: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> AdaptiveDayRoutineResponse:
    return generate_day_schedule(db, target_date, preserve_locked=preserve_locked)


@router.post("/generate-week", response_model=list[AdaptiveDayRoutineResponse])
def trigger_week_generation(
    start_date: date | None = Query(default=None),
    rebalance: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[AdaptiveDayRoutineResponse]:
    if rebalance:
        return clear_future_planned_blocks_and_rebalance(db, start_date=start_date)
    return generate_week_schedule(db, start_date=start_date)


@router.patch("/blocks/{block_id}", response_model=DailyScheduleBlockRead)
def update_schedule_block(
    block_id: int,
    payload: DailyScheduleBlockUpdate,
    db: Session = Depends(get_db),
) -> DailyScheduleBlockRead:
    block = db.get(DailyScheduleBlock, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="Schedule block not found")

    prev_status = block.status
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(block, k, v)

    # When a task-linked block transitions to completed, credit its duration toward completed_hours!
    if (
        prev_status != "completed"
        and block.status == "completed"
        and block.task_id is not None
    ):
        task = db.get(MonthlyTask, block.task_id)
        if task is not None:
            dur_hrs = max(
                0.0,
                (
                    (block.end_time.hour * 60 + block.end_time.minute)
                    - (block.start_time.hour * 60 + block.start_time.minute)
                )
                / 60.0,
            )
            task.completed_hours = round(
                min(task.estimated_hours, task.completed_hours + dur_hrs), 2
            )
            if task.completed_hours >= task.estimated_hours:
                task.status = "done"
            elif task.status == "todo":
                task.status = "in_progress"

    db.commit()
    db.refresh(block)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    return serialize_block(block, subs)


@router.post("/blocks/{block_id}/move", response_model=DailyScheduleBlockRead)
def relocate_schedule_block(
    block_id: int,
    payload: MoveBlockRequest,
    db: Session = Depends(get_db),
) -> DailyScheduleBlockRead:
    return move_schedule_block(
        db,
        block_id=block_id,
        target_date=payload.target_date,
        preferred_window=payload.preferred_window,
    )


@router.get("/tasks", response_model=list[MonthlyTaskRead])
def get_tasks(
    include_done: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[MonthlyTaskRead]:
    return list_monthly_tasks(db, include_done=include_done)


@router.post("/tasks", response_model=MonthlyTaskRead, status_code=201)
def create_task(
    payload: MonthlyTaskCreate,
    db: Session = Depends(get_db),
) -> MonthlyTaskRead:
    if payload.subject_id is not None and db.get(Subject, payload.subject_id) is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    task = MonthlyTask(**payload.model_dump(), status="todo", completed_hours=0.0)
    db.add(task)
    db.commit()
    db.refresh(task)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    return serialize_monthly_task(task, subs)


@router.patch("/tasks/{task_id}", response_model=MonthlyTaskRead)
def update_task(
    task_id: int,
    payload: MonthlyTaskUpdate,
    db: Session = Depends(get_db),
) -> MonthlyTaskRead:
    task = db.get(MonthlyTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Monthly task not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(task, k, v)

    if task.status == "done" and task.completed_hours < task.estimated_hours:
        task.completed_hours = task.estimated_hours

    db.commit()
    db.refresh(task)
    subs = {s.id: s for s in db.scalars(select(Subject)).all()}
    return serialize_monthly_task(task, subs)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    task = db.get(MonthlyTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Monthly task not found")
    db.delete(task)
    db.commit()
    return {"deleted": True}
