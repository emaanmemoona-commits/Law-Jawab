from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.db.session import get_db
from app.models.user import User
from app.schemas.contracts import (
    AskRequest,
    AskResponse,
    CitationRef,
    JudgmentOut,
    LawOut,
    ProvisionOut,
)
from app.services.audit import record_audit_event
from app.services.case_analysis import analyze_case
from app.services.rag import answer_legal_question, load_local_index
from app.services.retrieval import hybrid_search_memory, hybrid_search_postgres

router = APIRouter()

SAMPLE_CITATION = CitationRef(
    chunk_id="prov_497",
    citation="Section 497, Code of Criminal Procedure, 1898",
    authority="Code of Criminal Procedure, 1898",
    status="verified",
    source_url="https://pakistancode.gov.pk",
    excerpt="When any person accused of any non-bailable offence is arrested or detained without warrant...",
)


class CaseAnalyzeRequest(BaseModel):
    case_text: str = "Police arrested accused without warrant in a non-bailable theft case and seeks post-arrest bail."
    verified_only: bool = False


@router.get("/laws", response_model=list[LawOut], tags=["Library"])
def list_laws_stub():
    return [
        LawOut(id=1, title="Code of Criminal Procedure, 1898", short_title="CrPC", year=1898, status="verified"),
        LawOut(id=2, title="Constitution of the Islamic Republic of Pakistan", short_title="Constitution 1973", year=1973, status="verified"),
    ]


@router.get("/laws/{law_id}", response_model=LawOut, tags=["Library"])
def get_law_stub(law_id: int):
    return LawOut(id=law_id, title="Code of Criminal Procedure, 1898", short_title="CrPC", year=1898, status="verified")


@router.get("/provisions/{provision_id}", response_model=ProvisionOut, tags=["Library"])
def get_provision_stub(provision_id: int):
    return ProvisionOut(
        id=provision_id,
        law_id=1,
        provision_no="497",
        heading="When bail may be taken in case of non-bailable offence",
        body="When any person accused of any non-bailable offence is arrested or detained without warrant...",
        status="verified",
        source_url="https://pakistancode.gov.pk",
    )


@router.get("/judgments", response_model=list[JudgmentOut], tags=["Judgments"])
def list_judgments_stub():
    return [
        JudgmentOut(
            id=1,
            citation="2023 SCMR 123",
            title="State vs. Muhammad Ali",
            court="Supreme Court of Pakistan",
            date="2023-04-12",
            status="verified",
            source_url="https://supremecourt.gov.pk",
        )
    ]


@router.get("/judgments/{judgment_id}", response_model=JudgmentOut, tags=["Judgments"])
def get_judgment_stub(judgment_id: int):
    return JudgmentOut(
        id=judgment_id,
        citation="2023 SCMR 123",
        title="State vs. Muhammad Ali",
        court="Supreme Court of Pakistan",
        date="2023-04-12",
        status="verified",
        source_url="https://supremecourt.gov.pk",
    )


@router.get("/search", tags=["Search"])
def search_endpoint(
    q: str = Query(..., description="Search query"),
    source_type: str | None = Query(None, alias="type"),
    court: str | None = None,
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    verified_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Annotated[Session, Depends(get_db)],
):
    hits = []
    try:
        hits = hybrid_search_postgres(db, q, top_k=50, verified_only=verified_only)
    except SQLAlchemyError:
        hits = []

    if not hits:
        chunks, vectors = load_local_index()
        if chunks:
            hits = hybrid_search_memory(chunks, vectors, q, top_k=50, verified_only=verified_only)

    if not hits:
        return {"query": q, "page": page, "page_size": page_size, "total": 1, "results": [SAMPLE_CITATION]}

    if source_type:
        hits = [h for h in hits if h.source_type == source_type]
    if court:
        court_q = court.strip().lower()
        hits = [h for h in hits if court_q in h.authority.lower() or court_q in h.citation.lower()]
    if from_date:
        year_from = from_date[:4]
        hits = [
            h
            for h in hits
            if any(tok >= year_from for tok in h.citation.split() if tok.isdigit() and len(tok) == 4)
            or year_from in h.authority
        ]
    if to_date:
        year_to = to_date[:4]
        hits = [
            h
            for h in hits
            if any(tok <= year_to for tok in h.citation.split() if tok.isdigit() and len(tok) == 4)
            or year_to in h.authority
        ]

    total = len(hits)
    start = (page - 1) * page_size
    paged_hits = hits[start : start + page_size]
    refs = [h.to_citation_ref() for h in paged_hits]
    return {"query": q, "page": page, "page_size": page_size, "total": total, "results": refs}


@router.post("/assistant/ask", response_model=AskResponse, tags=["Assistant"])
def ask_assistant_endpoint(payload: AskRequest):
    response, _report = answer_legal_question(payload.question)
    return response


@router.post("/cases/analyze", tags=["Cases"])
def analyze_case_endpoint(payload: CaseAnalyzeRequest | None = None):
    req = payload or CaseAnalyzeRequest()
    result = analyze_case(req.case_text, verified_only=req.verified_only)
    return {
        "case_id": 101,
        "legal_domain": result.legal_domain,
        "issues": result.extracted_issues,
        "summary": result.memo.summary,
        "applicable_provisions": result.memo.applicable_provisions,
        "supporting_precedents": result.memo.supporting_judgments,
        "contrary_precedents": result.memo.contrary_judgments,
        "reasoning": result.memo.reasoning,
        "counter_arguments": result.counter_arguments,
        "next_steps": result.next_steps,
        "uncertainty_notes": result.memo.uncertainty_notes,
        "sources": result.memo.sources,
    }


@router.post("/workspaces", tags=["Workspaces"])
def create_workspace_stub():
    return {"id": 1, "title": "Bail Petition - FIR 42/2026", "owner_id": 1}


@router.get("/workspaces", tags=["Workspaces"])
def list_workspaces_stub():
    return [{"id": 1, "title": "Bail Petition - FIR 42/2026", "owner_id": 1}]


@router.post("/workspaces/{workspace_id}/items", tags=["Workspaces"])
def add_workspace_item_stub(workspace_id: int):
    return {"id": 10, "workspace_id": workspace_id, "type": "note", "content": "Draft bail grounds"}


@router.get("/workspaces/{workspace_id}/items", tags=["Workspaces"])
def list_workspace_items_stub(workspace_id: int):
    return [{"id": 10, "workspace_id": workspace_id, "type": "note", "content": "Draft bail grounds"}]


@router.post("/documents/upload", tags=["Documents"])
def upload_document_stub():
    return {"document_id": 55, "filename": "fir_copy.pdf", "status": "processing"}


@router.get("/documents/{document_id}", tags=["Documents"])
def get_document_stub(document_id: int):
    return {"document_id": document_id, "filename": "fir_copy.pdf", "status": "completed", "extracted_citations": ["Section 497 CrPC"]}


@router.patch(
    "/admin/documents/{document_id}/status",
    tags=["Admin"],
)
def admin_update_status_stub(
    document_id: int,
    request: Request,
    current_user: Annotated[User, Depends(require_role("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    record_audit_event(
        db,
        action="admin.document_status.requested",
        resource_type="document",
        resource_id=str(document_id),
        actor_user_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"document_id": document_id, "status": "verified"}
