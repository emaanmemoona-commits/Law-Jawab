"""
Verification queue (Person B lane, Day 6).

The project rule: anything a second person has not checked against the
official source stays "unverified". These admin routes list what still
needs checking and record a check:

    GET   /admin/verification-queue?status=unverified&law=CrPC&limit=50&offset=0
    PATCH /admin/verification/{item_id}   body: {"status": "verified", "checked_by": "...", "note": "..."}

Checks are saved in data/verified.csv. Run scripts/parse_corpus.py (and then
build_embeddings.py) to push new statuses into the corpus and the AI index.

main.py: include BEFORE the stubs router:
    from app.api.verification import router as verification_router
    app.include_router(verification_router, prefix="/api")
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth.dependencies import require_role
from app.services.document_analyzer import load_seed
from app.services.verification import ALLOWED_STATUSES, load_statuses, record_check

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_role("admin"))])


class CheckIn(BaseModel):
    status: str = Field(..., description="verified | needs_review | unverified | superseded")
    checked_by: str = Field(..., min_length=1, max_length=80)
    note: str = Field("", max_length=300)


def _library_items() -> list[dict]:
    """Every provision and judgment with its CURRENT status (seed + newer checks)."""
    statuses = load_statuses()
    items = []
    for p in load_seed("provisions.json"):
        check = statuses.get(p["id"])
        items.append({
            "id": p["id"], "kind": "provision", "law": p["law_short_name"],
            "label": p.get("label"), "heading": p.get("heading"),
            "status": check["status"] if check else p.get("status", "unverified"),
            "preview": (p.get("text") or "")[:240], "order": p.get("order", 0),
        })
    for j in load_seed("judgments.json"):
        check = statuses.get(j["id"])
        items.append({
            "id": j["id"], "kind": "judgment", "law": None,
            "label": j.get("citation") or j.get("case_number") or j.get("title"),
            "heading": j.get("title"),
            "status": check["status"] if check else j.get("status", "unverified"),
            "preview": (j.get("full_text") or "")[:240], "order": 0,
            "source_url": j.get("official_url"),
        })
    return items


@router.get("/verification-queue")
def verification_queue(
    status: str = Query("unverified"),
    law: str | None = Query(None, description="e.g. CrPC, PPC, Constitution"),
    kind: str | None = Query(None, description="provision or judgment"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict:
    if status not in ALLOWED_STATUSES:
        raise HTTPException(status_code=400, detail=f"status must be one of {sorted(ALLOWED_STATUSES)}")
    everything = _library_items()
    items = [i for i in everything
             if i["status"] == status
             and (law is None or (i["law"] or "").lower() == law.lower())
             and (kind is None or i["kind"] == kind)]
    counts: dict[str, int] = {}
    for i in everything:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    return {"total": len(items), "counts": counts, "items": items[offset: offset + limit]}


@router.patch("/verification/{item_id}")
def record_verification(item_id: str, body: CheckIn) -> dict:
    if item_id not in {i["id"] for i in _library_items()}:
        raise HTTPException(status_code=404, detail="No provision or judgment with this id")
    try:
        row = record_check(item_id, body.status, body.checked_by, body.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**row, "message": "Saved. Run scripts/parse_corpus.py to apply it to the corpus."}
