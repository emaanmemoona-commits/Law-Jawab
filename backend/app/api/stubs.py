from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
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

router = APIRouter()

SAMPLE_CITATION = CitationRef(
    chunk_id="prov_497",
    citation="Section 497, Code of Criminal Procedure, 1898",
    authority="Code of Criminal Procedure, 1898",
    status="verified",
    source_url="https://pakistancode.gov.pk/",
    excerpt="When any person accused of any non-bailable offence is arrested or detained without warrant...",
)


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
        source_url="https://pakistancode.gov.pk/",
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
            source_url="https://www.supremecourt.gov.pk/",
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
        source_url="https://www.supremecourt.gov.pk/",
    )


@router.get("/search", tags=["Search"])
def search_stub(
    q: str = Query(..., description="Search query"),
    type: str | None = None,
    court: str | None = None,
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    page: int = 1,
):
    return {"query": q, "page": page, "total": 1, "results": [SAMPLE_CITATION]}


@router.get("/search/suggest", tags=["Search"])
def suggest_stub(q: str = Query(...)):
    return {"suggestions": ["Section 497 CrPC", "Article 10A Constitution", "2023 SCMR 123"]}


@router.post("/assistant/ask", response_model=AskResponse, tags=["Assistant"])
def ask_assistant_stub(payload: AskRequest):
    return AskResponse(
        summary="Post-arrest bail in non-bailable offences is governed by Section 497 CrPC.",
        applicable_provisions=[SAMPLE_CITATION],
        supporting_judgments=[],
        contrary_judgments=[],
        reasoning="Under Section 497(2) CrPC, where there are no reasonable grounds for believing the accused committed a non-bailable offence, further inquiry applies [prov_497].",
        uncertainty_notes="Stub response for Day 1 UI wiring; verify exact facts before reliance.",
        sources=[SAMPLE_CITATION],
    )


@router.post("/cases/analyze", tags=["Cases"])
def analyze_case_stub():
    return {
        "case_id": 101,
        "issues": ["Entitlement to post-arrest bail under Section 497 CrPC"],
        "applicable_provisions": [SAMPLE_CITATION],
        "supporting_precedents": [],
        "contrary_precedents": [],
        "uncertainty_notes": "Stub analysis generated for Day 1 frontend integration.",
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


@router.post("/admin/sources/upload", tags=["Admin"])
def admin_upload_source_stub(
    request: Request,
    current_user: Annotated[User, Depends(require_role("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    record_audit_event(
        db,
        action="admin.source_upload.requested",
        resource_type="source",
        actor_user_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"document_id": 12, "status": "unverified", "message": "Queued for text extraction"}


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


@router.get("/admin/ingestion", tags=["Admin"], dependencies=[Depends(require_role("admin"))])
def admin_ingestion_status_stub():
    return {"total_documents": 12, "verified": 4, "unverified": 8, "failed": 0}
