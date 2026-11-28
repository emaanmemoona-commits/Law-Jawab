import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.stubs import assistant_rate_limiter
from app.auth.tokens import create_access_token
from app.db.session import Base, get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.legal_corpus import Workspace, WorkspaceItem
from app.models.role import Role
from app.models.user import User
from app.schemas.contracts import AskResponse
from app.services.chunker import LegalChunk
from app.services.citation_validator import ValidationReport
from app.services.rag import AssistantTimeoutError, AssistantUnavailableError
from app.services.retrieval import embed_texts


@pytest.fixture
def assistant_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_tables = [
        table for table in Base.metadata.sorted_tables if table.name != "legal_chunks"
    ]
    Base.metadata.create_all(engine, tables=test_tables)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with test_session() as db:
        role = Role(name="student_general")
        db.add(role)
        db.flush()
        user = User(
            email="assistant.user@example.com",
            password_hash="test-hash",
            full_name="Assistant User",
            role_id=role.id,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    assistant_rate_limiter.clear()
    headers = {
        "Authorization": (
            f"Bearer {create_access_token(user_id=user_id, role='student_general')}"
        )
    }
    try:
        with TestClient(app) as client:
            yield client, headers, test_session, user_id, assistant_rate_limiter
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_api_search_assistant_and_case_analysis_endpoints(
    monkeypatch, assistant_client
):
    client, headers, session_factory, user_id, _limiter = assistant_client
    sample_chunk = LegalChunk(
        chunk_id="CrPC-497",
        source_type="statute",
        citation="Section 497 CrPC",
        authority="Code of Criminal Procedure, 1898",
        jurisdiction="Pakistan",
        status="verified",
        source_url="https://pakistancode.gov.pk",
        text="When any person accused of any non-bailable offence is arrested without warrant, he may be released on bail.",
        token_estimate=25,
    )
    sample_vecs = embed_texts([sample_chunk.text])
    monkeypatch.setattr("app.api.stubs.load_local_index", lambda: ([sample_chunk], sample_vecs))
    monkeypatch.setattr("app.services.rag.load_local_index", lambda: ([sample_chunk], sample_vecs))
    monkeypatch.setattr("app.services.case_analysis.load_local_index", lambda: ([sample_chunk], sample_vecs))

    def fake_ollama(_prompt: str) -> dict:
        return {
            "insufficient_authority": False,
            "summary": "Bail is governed by [CrPC-497].",
            "applicable_provisions": [{"chunk_id": "CrPC-497"}],
            "supporting_judgments": [],
            "contrary_judgments": [],
            "reasoning": "Section 497 CrPC [CrPC-497] permits bail in non-bailable offences.",
            "counter_arguments": ["Risk of abscondence."],
            "next_steps": ["File bail petition before Sessions Court."],
            "uncertainty_notes": "",
        }

    monkeypatch.setattr("app.services.case_analysis.call_ollama_json", fake_ollama)
    answer = AskResponse(
        summary="Bail may be considered under Section 497 CrPC.",
        applicable_provisions=[],
        supporting_judgments=[],
        contrary_judgments=[],
        reasoning="The retrieved evidence concerns bail.",
        uncertainty_notes=None,
        sources=[],
    )
    monkeypatch.setattr(
        "app.api.stubs.answer_legal_question",
        lambda *_args, **_kwargs: (answer, ValidationReport(is_valid=True)),
    )

    s_resp = client.get("/api/search", params={"q": "Section 497 bail non-bailable"})
    assert s_resp.status_code == 200
    assert next(iter(s_resp.json()["results"]))["chunk_id"] == "CrPC-497"

    workspace_response = client.post(
        "/api/workspaces",
        headers=headers,
        json={"title": "Bail research"},
    )
    assert workspace_response.status_code == 201
    workspace_id = workspace_response.json()["id"]

    question = "Can an accused get bail in a non-bailable offence?"
    a_resp = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": question, "workspace_id": workspace_id},
    )
    assert a_resp.status_code == 200
    assert a_resp.json()["summary"] == answer.summary
    with session_factory() as db:
        conversation = (
            db.query(WorkspaceItem)
            .filter_by(workspace_id=workspace_id, item_type="assistant_conversation")
            .one()
        )
        assert conversation.content["question"] == question
        assert conversation.content["answer"]["summary"] == answer.summary
        audit = db.query(AuditLog).one()
        assert audit.actor_user_id == user_id
        assert audit.action == "assistant.ask.succeeded"

    c_resp = client.post("/api/cases/analyze", json={"case_text": "Accused arrested without warrant for theft seeks bail."})
    assert c_resp.status_code == 200
    assert next(iter(c_resp.json()["sources"]))["chunk_id"] == "CrPC-497"


def test_assistant_ask_requires_authentication(assistant_client):
    client, _headers, _session_factory, _user_id, _limiter = assistant_client

    response = client.post("/api/assistant/ask", json={"question": "Can bail be granted?"})

    assert response.status_code == 401


def test_assistant_ask_rejects_client_supplied_owner_id(assistant_client):
    client, headers, _session_factory, _user_id, _limiter = assistant_client

    response = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Can bail be granted?", "owner_id": 1},
    )

    assert response.status_code == 422


def test_assistant_ask_rejects_foreign_workspace(assistant_client, monkeypatch):
    client, headers, session_factory, _user_id, _limiter = assistant_client
    with session_factory() as db:
        role = Role(name="lawyer_researcher")
        db.add(role)
        db.flush()
        owner = User(
            email="other.user@example.com",
            password_hash="test-hash",
            full_name="Other User",
            role_id=role.id,
        )
        db.add(owner)
        db.flush()
        workspace = Workspace(owner_id=owner.id, title="Private workspace")
        db.add(workspace)
        db.commit()
        foreign_workspace_id = workspace.id

    def should_not_run(*_args, **_kwargs):
        pytest.fail("RAG must not run for a workspace owned by another user.")

    monkeypatch.setattr("app.api.stubs.answer_legal_question", should_not_run)
    response = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={
            "question": "Can bail be granted?",
            "workspace_id": foreign_workspace_id,
        },
    )

    assert response.status_code == 404


def test_assistant_ask_is_rate_limited_per_user(assistant_client, monkeypatch):
    client, headers, _session_factory, _user_id, limiter = assistant_client
    monkeypatch.setattr(limiter, "limit", 1)
    answer = AskResponse(
        summary="Grounded response.",
        applicable_provisions=[],
        supporting_judgments=[],
        contrary_judgments=[],
        reasoning="Supported by retrieved evidence.",
        uncertainty_notes=None,
        sources=[],
    )
    monkeypatch.setattr(
        "app.api.stubs.answer_legal_question",
        lambda *_args, **_kwargs: (answer, ValidationReport(is_valid=True)),
    )
    payload = {"question": "Can bail be granted?"}

    first = client.post("/api/assistant/ask", headers=headers, json=payload)
    second = client.post("/api/assistant/ask", headers=headers, json=payload)

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_action"),
    [
        (
            AssistantTimeoutError("timeout"),
            504,
            "assistant.ask.timed_out",
        ),
        (
            AssistantUnavailableError("unavailable"),
            503,
            "assistant.ask.failed",
        ),
    ],
)
def test_assistant_ask_maps_model_errors_and_audits(
    assistant_client,
    monkeypatch,
    error,
    expected_status,
    expected_action,
):
    client, headers, session_factory, user_id, _limiter = assistant_client

    def fail_generation(*_args, **_kwargs):
        raise error

    monkeypatch.setattr("app.api.stubs.answer_legal_question", fail_generation)
    response = client.post(
        "/api/assistant/ask",
        headers=headers,
        json={"question": "Can bail be granted?"},
    )

    assert response.status_code == expected_status
    assert "assistant" in response.json()["detail"].lower()
    with session_factory() as db:
        event = db.query(AuditLog).one()
        assert event.actor_user_id == user_id
        assert event.action == expected_action
