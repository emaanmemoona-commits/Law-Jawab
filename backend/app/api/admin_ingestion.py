"""
Admin ingestion routes (Person B lane):

    POST /admin/sources/upload     upload a PDF/DOCX/TXT, processed in the background
    GET  /admin/ingestion          the Ingestion Monitor: every job + summary counts
    GET  /admin/ingestion/{job_id} one job's details

OCR can take a while, so the upload returns at once with a job_id
(HTTP 202 = "accepted, working on it") and the heavy work runs in a
FastAPI BackgroundTask. The admin screen polls GET /admin/ingestion.

main.py: include this router BEFORE the stubs router, so it replaces the
Day-1 stubs of the same paths:
    from app.api.admin_ingestion import router as admin_ingestion_router
    app.include_router(admin_ingestion_router, prefix="/api")
Needs python-multipart (already in backend/requirements.txt).
"""

from __future__ import annotations

import logging
import os
import uuid
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.db.session import get_db
from app.models.user import User
from app.services.audit import record_audit_event
from app.services.ingestion import (
    MAX_FILE_BYTES,
    IngestionError,
    IngestionRegistry,
    ingest_bytes,
    validate_file,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_role("admin"))],
)
registry = IngestionRegistry()


def _run_job(job_id: str, filename: str, data: bytes, content_type: str | None) -> None:
    """Runs in the background. Every result is written to the registry."""
    try:
        ingest_bytes(filename, data, declared_mime=content_type, registry=registry, job_id=job_id)
    except IngestionError as exc:
        logger.info("Job %s ended: %s", job_id, exc.code)  # already recorded in registry
    except Exception:
        logger.exception("Job %s crashed", job_id)


@router.post("/sources/upload", status_code=202)
async def upload_source(
    background: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    # Read at most limit+1 bytes so a huge upload cannot fill the memory.
    data = await file.read(MAX_FILE_BYTES + 1)
    filename = file.filename or "upload"
    try:
        validate_file(filename, data, file.content_type)  # fast checks before queueing
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message})

    job_id = uuid.uuid4().hex
    registry.upsert(job_id, original_filename=os.path.basename(filename), status="queued")
    record_audit_event(
        db,
        action="admin.source_upload.requested",
        resource_type="source",
        resource_id=job_id,
        actor_user_id=current_user.id,
        request=request,
    )
    db.commit()
    background.add_task(_run_job, job_id, filename, data, file.content_type)
    # "document_id"/"message" keep the Day-1 stub's shape for the frontend.
    return {"job_id": job_id, "document_id": job_id, "status": "unverified",
            "job_status": "queued", "message": "Queued for text extraction"}


@router.get("/ingestion")
def ingestion_monitor(limit: int = 100) -> dict:
    jobs = registry.list_jobs()
    counts = Counter(j.get("status", "unknown") for j in jobs)
    low_conf = [j for j in jobs if j.get("low_confidence_pages")]
    return {
        # Day-1 stub keys, kept so the existing admin screen still works
        "total_documents": len(jobs),
        "verified": 0,  # verification is done on library records, not upload jobs
        "unverified": counts.get("done", 0),
        "failed": counts.get("failed", 0),
        "summary": {
            "total": len(jobs),
            "done": counts.get("done", 0),
            "queued_or_processing": counts.get("queued", 0) + counts.get("processing", 0),
            "failed": counts.get("failed", 0),
            "duplicates": counts.get("duplicate", 0),
            "files_with_low_ocr_confidence": len(low_conf),
        },
        "jobs": jobs[: max(1, min(limit, 500))],
    }


@router.get("/ingestion/{job_id}")
def ingestion_job(job_id: str) -> dict:
    for job in registry.list_jobs():
        if job["job_id"] == job_id:
            return job
    raise HTTPException(status_code=404, detail="No such job")
