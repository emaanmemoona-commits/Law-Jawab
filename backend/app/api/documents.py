"""
Document Analyzer routes (Person B lane, Day 5):

    POST /documents/upload          upload a case file -> citations found + linked
    GET  /documents/{document_id}   the saved analysis

main.py: include BEFORE the stubs router so these replace the Day-1 stubs:
    from app.api.documents import router as documents_router
    app.include_router(documents_router, prefix="/api")

These are user routes. When Person A's login is merged, add his
"logged-in user" dependency to `router = APIRouter(...)` below.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.document_analyzer import analyze_upload, get_analysis
from app.services.ingestion import MAX_FILE_BYTES, IngestionError

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload")
def upload_document(file: Annotated[UploadFile, File()]) -> dict:
    # A plain "def" route: FastAPI runs it in a worker thread, so slow OCR
    # does not block other requests.
    data = file.file.read(MAX_FILE_BYTES + 1)  # never read more than the limit
    try:
        return analyze_upload(file.filename or "upload", data, file.content_type)
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message}) from exc


@router.get("/{document_id}")
def get_document(document_id: str) -> dict:
    result = get_analysis(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="No analysis with this id")
    return result
