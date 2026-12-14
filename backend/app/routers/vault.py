"""Path-Jailed Local Material Vault Upload, Search, Inline Preview, Download, and Delete Routes."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.subject_hub import StudyMaterial, SyllabusUnit
from app.models.timetable import Subject
from app.schemas.subject_hub import StudyMaterialRead
from app.services.subject_vault_service import (
    resolve_jailed_vault_path,
    save_uploaded_material,
)

router = APIRouter(prefix="/api/vault", tags=["vault"])


@router.get("", response_model=list[StudyMaterialRead])
def search_materials(
    subject_id: int | None = Query(default=None),
    unit_id: int | None = Query(default=None),
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[StudyMaterialRead]:
    stmt = (
        select(StudyMaterial)
        .options(joinedload(StudyMaterial.subject))
        .order_by(StudyMaterial.uploaded_at.desc())
    )
    if subject_id is not None:
        stmt = stmt.where(StudyMaterial.subject_id == subject_id)
    if unit_id is not None:
        stmt = stmt.where(StudyMaterial.unit_id == unit_id)

    rows = db.scalars(stmt).all()
    unit_ids = {r.unit_id for r in rows}
    units = (
        db.scalars(select(SyllabusUnit).where(SyllabusUnit.id.in_(unit_ids))).all()
        if unit_ids
        else []
    )
    unit_title_map = {u.id: u.title for u in units}

    q_lower = q.strip().lower() if q else None
    tag_lower = tag.strip().lower() if tag else None

    results: list[StudyMaterialRead] = []
    for m in rows:
        tags_list = m.tags or []
        if q_lower:
            matches_name = q_lower in m.filename.lower()
            matches_tag = any(q_lower in t.lower() for t in tags_list)
            if not (matches_name or matches_tag):
                continue
        if tag_lower and not any(tag_lower == t.lower() for t in tags_list):
            continue

        sub: Subject | None = m.subject
        results.append(
            StudyMaterialRead(
                id=m.id,
                subject_id=m.subject_id,
                subject_code=sub.code if sub else "",
                subject_name=sub.name if sub else "",
                unit_id=m.unit_id,
                unit_title=unit_title_map.get(m.unit_id, ""),
                filename=m.filename,
                relative_local_path=m.relative_local_path,
                file_type=m.file_type,
                file_size_bytes=m.file_size_bytes,
                tags=tags_list,
                uploaded_at=m.uploaded_at,
            )
        )
    return results


@router.post("/upload", response_model=StudyMaterialRead, status_code=201)
async def upload_material(
    subject_id: int = Form(...),
    unit_id: int = Form(...),
    tags: str = Form(default=""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> StudyMaterialRead:
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    return await save_uploaded_material(
        db=db,
        subject_id=subject_id,
        unit_id=unit_id,
        upload=file,
        tags=tag_list,
    )


@router.get("/{material_id}/file")
def serve_material_file(
    material_id: int,
    download: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> FileResponse:
    material = db.get(StudyMaterial, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="Study material not found")

    jailed_path = resolve_jailed_vault_path(material.relative_local_path)
    if not jailed_path.is_file():
        raise HTTPException(status_code=404, detail="Local material file missing on disk")

    guessed_mime, _ = mimetypes.guess_type(jailed_path.name)
    if material.file_type == "markdown":
        media_type = "text/plain; charset=utf-8"
    else:
        media_type = guessed_mime or "application/octet-stream"

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=jailed_path,
        media_type=media_type,
        filename=material.filename if download else None,
        content_disposition_type=disposition,
    )


@router.delete("/{material_id}")
def delete_material(material_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    material = db.get(StudyMaterial, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="Study material not found")

    try:
        jailed_path = resolve_jailed_vault_path(material.relative_local_path)
        if jailed_path.is_file():
            jailed_path.unlink()
    except HTTPException:
        pass

    db.delete(material)
    db.commit()
    return {"deleted": True}
