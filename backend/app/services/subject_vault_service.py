"""Deterministic Subject Hub Progress & Path-Jailed Local Material Vault Service."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models.subject_hub import LectureLink, StudyMaterial, SyllabusTopic, SyllabusUnit
from app.models.timetable import Subject
from app.schemas.subject_hub import (
    LectureLinkRead,
    StudyMaterialRead,
    SubjectDetailRead,
    SyllabusTopicRead,
    SyllabusUnitRead,
)
from app.schemas.timetable import SubjectSummaryRead
from app.services.attendance_sgpa_service import (
    compute_subject_grade_requirement,
    get_subject_attendance_stats,
)
from app.services.timetable_service import get_or_create_profile

TOPIC_EXAM_WEIGHTS: dict[str, float] = {
    "high_pyq": 3.0,
    "medium": 2.0,
    "low": 1.0,
}


def compute_syllabus_completion(units: list[SyllabusUnit]) -> tuple[int, int, float, float]:
    """
    Return (total_topics, completed_topics, unweighted_completion_pct, weighted_completion_pct).
    """
    total_topics = 0
    completed_topics = 0
    total_weight = 0.0
    completed_weight = 0.0

    for unit in units:
        for topic in unit.topics:
            total_topics += 1
            w = TOPIC_EXAM_WEIGHTS.get(topic.exam_weight, 2.0)
            total_weight += w
            if topic.is_completed:
                completed_topics += 1
                completed_weight += w

    if total_topics == 0:
        return 0, 0, 0.0, 0.0

    unweighted_pct = round((completed_topics / total_topics) * 100.0, 2)
    weighted_pct = round((completed_weight / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
    return total_topics, completed_topics, unweighted_pct, weighted_pct


def build_subject_summary(
    db: Session, subject: Subject, threshold_pct: float | None = None
) -> SubjectSummaryRead:
    if threshold_pct is None:
        threshold_pct = get_or_create_profile(db).attendance_threshold

    total_topics, completed_topics, comp_pct, weighted_pct = compute_syllabus_completion(
        subject.units
    )
    att = get_subject_attendance_stats(db, subject, threshold_pct)

    return SubjectSummaryRead(
        id=subject.id,
        code=subject.code,
        name=subject.name,
        slug=subject.slug,
        credits=subject.credits,
        is_elective=subject.is_elective,
        is_enrolled=subject.is_enrolled,
        lab_batch=subject.lab_batch,
        difficulty=subject.difficulty,
        target_grade=subject.target_grade,
        internal_marks=subject.internal_marks,
        internal_max_marks=subject.internal_max_marks,
        end_sem_max_marks=subject.end_sem_max_marks,
        crunch_mode_active=subject.crunch_mode_active,
        total_topics=total_topics,
        completed_topics=completed_topics,
        completion_pct=comp_pct,
        weighted_completion_pct=weighted_pct,
        materials_count=len(subject.study_materials),
        links_count=len(subject.lecture_links),
        attended_classes=att.attended,
        conducted_classes=att.conducted,
        attendance_pct=att.attendance_pct,
        safe_skips=att.safe_skips,
        recovery_classes_needed=att.recovery_classes_needed,
        can_recover_attendance=att.can_recover,
    )


def build_subject_detail(db: Session, subject_id: int) -> SubjectDetailRead:
    subject = db.scalars(
        select(Subject)
        .options(
            joinedload(Subject.units).joinedload(SyllabusUnit.topics),
            joinedload(Subject.lecture_links),
            joinedload(Subject.study_materials),
        )
        .where(Subject.id == subject_id)
    ).unique().first()
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    profile = get_or_create_profile(db)
    summary = build_subject_summary(db, subject, profile.attendance_threshold)
    att = get_subject_attendance_stats(db, subject, profile.attendance_threshold)
    grade_req = compute_subject_grade_requirement(subject)

    unit_map = {u.id: u.title for u in subject.units}
    unit_reads: list[SyllabusUnitRead] = []
    for u in sorted(subject.units, key=lambda x: (x.order_index, x.unit_number)):
        u_total = len(u.topics)
        u_done = sum(1 for t in u.topics if t.is_completed)
        u_pct = round((u_done / u_total) * 100.0, 2) if u_total > 0 else 0.0
        unit_reads.append(
            SyllabusUnitRead(
                id=u.id,
                subject_id=u.subject_id,
                unit_number=u.unit_number,
                slug=u.slug,
                title=u.title,
                order_index=u.order_index,
                completion_pct=u_pct,
                topics=[
                    SyllabusTopicRead.model_validate(t)
                    for t in sorted(u.topics, key=lambda x: (x.order_index, x.id))
                ],
            )
        )

    mat_reads = [
        StudyMaterialRead(
            id=m.id,
            subject_id=m.subject_id,
            subject_code=subject.code,
            subject_name=subject.name,
            unit_id=m.unit_id,
            unit_title=unit_map.get(m.unit_id, ""),
            filename=m.filename,
            relative_local_path=m.relative_local_path,
            file_type=m.file_type,
            file_size_bytes=m.file_size_bytes,
            tags=m.tags or [],
            uploaded_at=m.uploaded_at,
        )
        for m in sorted(subject.study_materials, key=lambda x: x.uploaded_at, reverse=True)
    ]

    return SubjectDetailRead(
        summary=summary,
        units=unit_reads,
        lecture_links=[LectureLinkRead.model_validate(l) for l in subject.lecture_links],
        study_materials=mat_reads,
        attendance=att,
        grade_requirement=grade_req,
    )


def classify_file_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in {".md", ".markdown", ".txt"}:
        return "markdown"
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}:
        return "image"
    if ext in {".ppt", ".pptx", ".key"}:
        return "slides"
    return "other"


def sanitize_filename(raw_filename: str) -> str:
    """Strip directory components and dangerous characters from uploaded filename."""
    if not raw_filename:
        raise HTTPException(status_code=400, detail="Filename is required")
    # Reject explicit traversal tokens even inside raw paths if caller sends malicious strings
    base = raw_filename.replace("\\", "/").split("/")[-1].strip()
    base = re.sub(r"[^a-zA-Z0-9._ -]", "_", base).strip(" .")
    if not base or base in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return base


def resolve_jailed_vault_path(relative_path: str) -> Path:
    """
    Resolve a relative vault path strictly inside `./local_data/vault/`.
    Raises HTTP 403 on any path-traversal attempt (`../`, absolute drive paths, symlinks escaping vault).
    """
    vault_root = get_settings().vault_dir.resolve()
    vault_root.mkdir(parents=True, exist_ok=True)

    candidate = (vault_root / relative_path).resolve()
    if candidate == vault_root or not candidate.is_relative_to(vault_root):
        raise HTTPException(
            status_code=403,
            detail="Security violation: path escapes local study vault boundary.",
        )
    return candidate


async def save_uploaded_material(
    db: Session,
    subject_id: int,
    unit_id: int,
    upload: UploadFile,
    tags: list[str] | None = None,
) -> StudyMaterialRead:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found")

    unit = db.get(SyllabusUnit, unit_id)
    if unit is None or unit.subject_id != subject.id:
        raise HTTPException(status_code=404, detail="Syllabus unit not found for subject")

    safe_name = sanitize_filename(upload.filename or "document.bin")
    rel_dir = f"{subject.slug}/{unit.slug}"
    rel_path = f"{rel_dir}/{safe_name}"
    dest_path = resolve_jailed_vault_path(rel_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    # Deduplicate filename if a file already exists at that exact path
    if dest_path.exists():
        stem = dest_path.stem
        suffix = dest_path.suffix
        counter = 1
        while dest_path.exists():
            safe_name = f"{stem}_{counter}{suffix}"
            rel_path = f"{rel_dir}/{safe_name}"
            dest_path = resolve_jailed_vault_path(rel_path)
            counter += 1

    content = await upload.read()
    dest_path.write_bytes(content)

    material = StudyMaterial(
        subject_id=subject.id,
        unit_id=unit.id,
        filename=safe_name,
        relative_local_path=rel_path,
        file_type=classify_file_type(safe_name),
        file_size_bytes=len(content),
        tags=[t.strip() for t in (tags or []) if t.strip()],
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    return StudyMaterialRead(
        id=material.id,
        subject_id=subject.id,
        subject_code=subject.code,
        subject_name=subject.name,
        unit_id=unit.id,
        unit_title=unit.title,
        filename=material.filename,
        relative_local_path=material.relative_local_path,
        file_type=material.file_type,
        file_size_bytes=material.file_size_bytes,
        tags=material.tags or [],
        uploaded_at=material.uploaded_at,
    )
