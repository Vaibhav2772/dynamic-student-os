"""Subject Hub, Syllabus Units/Topics, Lecture Hyperlinks, and SGPA Calculator Routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.subject_hub import LectureLink, SyllabusTopic, SyllabusUnit
from app.models.timetable import Subject
from app.schemas.subject_hub import (
    LectureLinkCreate,
    LectureLinkRead,
    SGPACalculationRequest,
    SGPACalculationResponse,
    SubjectDetailRead,
    SyllabusTopicCreate,
    SyllabusTopicRead,
    SyllabusTopicUpdate,
    SyllabusUnitCreate,
    SyllabusUnitRead,
)
from app.schemas.timetable import SubjectCreate, SubjectSummaryRead, SubjectUpdate
from app.services.attendance_sgpa_service import calculate_semester_sgpa
from app.services.subject_vault_service import (
    build_subject_detail,
    build_subject_summary,
    compute_syllabus_completion,
)
from app.services.timetable_service import get_or_create_profile, slugify

router = APIRouter(prefix="/api/subjects", tags=["subjects"])


@router.get("", response_model=list[SubjectSummaryRead])
def list_subjects(
    enrolled_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[SubjectSummaryRead]:
    stmt = (
        select(Subject)
        .options(
            joinedload(Subject.units).joinedload(SyllabusUnit.topics),
            joinedload(Subject.study_materials),
            joinedload(Subject.lecture_links),
        )
        .order_by(Subject.code.asc())
    )
    if enrolled_only:
        stmt = stmt.where(Subject.is_enrolled.is_(True))

    subjects = db.scalars(stmt).unique().all()
    threshold = get_or_create_profile(db).attendance_threshold
    return [build_subject_summary(db, sub, threshold) for sub in subjects]


@router.post("", response_model=SubjectSummaryRead, status_code=201)
def create_subject(
    payload: SubjectCreate, db: Session = Depends(get_db)
) -> SubjectSummaryRead:
    code_upper = payload.code.strip().upper()
    existing = db.scalars(select(Subject).where(Subject.code == code_upper)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Subject code {code_upper} already exists")

    base_slug = slugify(f"{code_upper}-{payload.name}")
    slug = base_slug
    idx = 1
    while db.scalars(select(Subject).where(Subject.slug == slug)).first() is not None:
        slug = f"{base_slug}-{idx}"
        idx += 1

    data = payload.model_dump()
    data["code"] = code_upper
    subject = Subject(**data, slug=slug)
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return build_subject_summary(db, subject)


@router.get("/sgpa/calculate", response_model=SGPACalculationResponse)
def get_sgpa_calculation(db: Session = Depends(get_db)) -> SGPACalculationResponse:
    return calculate_semester_sgpa(db)


@router.post("/sgpa/calculate", response_model=SGPACalculationResponse)
def simulate_sgpa_calculation(
    payload: SGPACalculationRequest, db: Session = Depends(get_db)
) -> SGPACalculationResponse:
    return calculate_semester_sgpa(db, overrides=payload.overrides)


@router.get("/{subject_id}", response_model=SubjectDetailRead)
def get_subject(subject_id: int, db: Session = Depends(get_db)) -> SubjectDetailRead:
    return build_subject_detail(db, subject_id)


@router.patch("/{subject_id}", response_model=SubjectSummaryRead)
def update_subject(
    subject_id: int, payload: SubjectUpdate, db: Session = Depends(get_db)
) -> SubjectSummaryRead:
    subject = db.scalars(
        select(Subject)
        .options(
            joinedload(Subject.units).joinedload(SyllabusUnit.topics),
            joinedload(Subject.study_materials),
            joinedload(Subject.lecture_links),
        )
        .where(Subject.id == subject_id)
    ).unique().first()
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        if k == "code" and v is not None:
            v = v.strip().upper()
        setattr(subject, k, v)

    db.commit()
    db.refresh(subject)
    return build_subject_summary(db, subject)


@router.delete("/{subject_id}")
def delete_subject(subject_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")
    db.delete(subject)
    db.commit()
    return {"deleted": True}


@router.post("/{subject_id}/units", response_model=SyllabusUnitRead, status_code=201)
def create_unit(
    subject_id: int, payload: SyllabusUnitCreate, db: Session = Depends(get_db)
) -> SyllabusUnitRead:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    order_idx = payload.order_index if payload.order_index is not None else payload.unit_number
    unit = SyllabusUnit(
        subject_id=subject.id,
        unit_number=payload.unit_number,
        slug=slugify(f"unit-{payload.unit_number}-{payload.title}"),
        title=payload.title.strip(),
        order_index=order_idx,
    )
    db.add(unit)
    db.commit()
    db.refresh(unit)

    return SyllabusUnitRead(
        id=unit.id,
        subject_id=unit.subject_id,
        unit_number=unit.unit_number,
        slug=unit.slug,
        title=unit.title,
        order_index=unit.order_index,
        completion_pct=0.0,
        topics=[],
    )


@router.delete("/units/{unit_id}")
def delete_unit(unit_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    unit = db.get(SyllabusUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="Syllabus unit not found")
    db.delete(unit)
    db.commit()
    return {"deleted": True}


@router.post("/units/{unit_id}/topics", response_model=SyllabusTopicRead, status_code=201)
def create_topic(
    unit_id: int, payload: SyllabusTopicCreate, db: Session = Depends(get_db)
) -> SyllabusTopicRead:
    unit = db.scalars(
        select(SyllabusUnit)
        .options(joinedload(SyllabusUnit.topics))
        .where(SyllabusUnit.id == unit_id)
    ).unique().first()
    if unit is None:
        raise HTTPException(status_code=404, detail="Syllabus unit not found")

    next_order = (
        payload.order_index
        if payload.order_index is not None
        else (len(unit.topics) + 1)
    )
    topic = SyllabusTopic(
        unit_id=unit.id,
        title=payload.title.strip(),
        exam_weight=payload.exam_weight,
        estimated_mins=payload.estimated_mins,
        is_completed=payload.is_completed,
        order_index=next_order,
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return SyllabusTopicRead.model_validate(topic)


@router.patch("/topics/{topic_id}")
def update_topic(
    topic_id: int, payload: SyllabusTopicUpdate, db: Session = Depends(get_db)
) -> dict[str, Any]:
    topic = db.scalars(
        select(SyllabusTopic)
        .options(joinedload(SyllabusTopic.unit))
        .where(SyllabusTopic.id == topic_id)
    ).first()
    if topic is None:
        raise HTTPException(status_code=404, detail="Syllabus topic not found")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(topic, k, v)
    db.commit()
    db.refresh(topic)

    # Return exact recalculated subject completion stats in real time
    units = db.scalars(
        select(SyllabusUnit)
        .options(joinedload(SyllabusUnit.topics))
        .where(SyllabusUnit.subject_id == topic.unit.subject_id)
    ).unique().all()
    total_t, done_t, comp_pct, weighted_pct = compute_syllabus_completion(list(units))

    return {
        "topic": SyllabusTopicRead.model_validate(topic),
        "subject_id": topic.unit.subject_id,
        "total_topics": total_t,
        "completed_topics": done_t,
        "completion_pct": comp_pct,
        "weighted_completion_pct": weighted_pct,
    }


@router.delete("/topics/{topic_id}")
def delete_topic(topic_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    topic = db.get(SyllabusTopic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Syllabus topic not found")
    db.delete(topic)
    db.commit()
    return {"deleted": True}


@router.post("/{subject_id}/links", response_model=LectureLinkRead, status_code=201)
def create_lecture_link(
    subject_id: int, payload: LectureLinkCreate, db: Session = Depends(get_db)
) -> LectureLinkRead:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    link = LectureLink(
        subject_id=subject.id,
        unit_id=payload.unit_id,
        topic_id=payload.topic_id,
        title=payload.title.strip(),
        url=payload.url.strip(),
        platform=payload.platform.strip().lower(),
        notes=payload.notes,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return LectureLinkRead.model_validate(link)


@router.delete("/links/{link_id}")
def delete_lecture_link(link_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    link = db.get(LectureLink, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Lecture link not found")
    db.delete(link)
    db.commit()
    return {"deleted": True}
