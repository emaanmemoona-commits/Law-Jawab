import httpx
import pytest

from app.services.chunker import LegalChunk
from app.services.citation_validator import INSUFFICIENT_MSG, validate_and_sanitize_response
from app.services.rag import (
    FALLBACK_MODEL,
    AssistantTimeoutError,
    AssistantUnavailableError,
    answer_legal_question,
    call_ollama_json,
)
from app.services.retrieval import RetrievalResult, embed_texts


def _sample_evidence() -> list[RetrievalResult]:
    return [
        RetrievalResult(
            chunk_id="CrPC-497",
            source_type="statute",
            citation="Section 497 CrPC",
            authority="Code of Criminal Procedure, 1898",
            jurisdiction="Pakistan",
            status="verified",
            source_url="https://pakistancode.gov.pk",
            text="When any person accused of any non-bailable offence is arrested without warrant, he may be released on bail.",
            hybrid_score=0.04,
        )
    ]


def test_validator_strips_hallucinated_chunk_ids_and_flags_fake_quotes():
    evidence = _sample_evidence()
    hallucinated_llm_output = {
        "insufficient_authority": False,
        "summary": "Bail is governed by [CrPC-497] and fabricated [PPC-999].",
        "applicable_provisions": [{"chunk_id": "CrPC-497"}, {"chunk_id": "PPC-999"}],
        "supporting_judgments": [],
        "contrary_judgments": [],
        "reasoning": 'The statute states "Every accused gets automatic bail within 5 minutes" under [PPC-999].',
        "uncertainty_notes": "",
    }
    response, report = validate_and_sanitize_response(hallucinated_llm_output, evidence)
    assert report.is_valid is False
    assert "PPC-999" in report.invalid_chunk_ids
    assert len(report.unverified_quotes) == 1
    assert [s.chunk_id for s in response.sources] == ["CrPC-497"]
    assert "[PPC-999]" not in response.summary


def test_validator_refuses_when_evidence_pack_is_empty():
    response, report = validate_and_sanitize_response({"summary": "Some answer"}, [])
    assert response.summary == INSUFFICIENT_MSG
    assert response.sources == []
    assert report.is_valid is True


def test_end_to_end_rag_pipeline_with_mock_llm(monkeypatch):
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
    monkeypatch.setattr("app.services.rag.load_local_index", lambda: ([sample_chunk], sample_vecs))

    def fake_ollama(_prompt: str) -> dict:
        return {
            "insufficient_authority": False,
            "summary": "Under [CrPC-497], an accused arrested without warrant in a non-bailable offence may be released on bail.",
            "applicable_provisions": [{"chunk_id": "CrPC-497"}],
            "supporting_judgments": [],
            "contrary_judgments": [],
            "reasoning": "Section 497 CrPC [CrPC-497] directly governs bail in non-bailable offences.",
            "uncertainty_notes": "",
        }

    response, report = answer_legal_question(
        "Can an accused arrested without warrant get bail in a non-bailable offence?",
        llm_fn=fake_ollama,
    )
    assert report.is_valid is True
    assert any(s.chunk_id == "CrPC-497" for s in response.sources)


def test_ollama_timeout_uses_configured_timeout_and_raises_timeout_error(monkeypatch):
    observed_timeouts = []

    def timeout_request(_url, *, json, timeout):
        observed_timeouts.append(timeout)
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr("app.services.rag.httpx.post", timeout_request)

    with pytest.raises(AssistantTimeoutError):
        call_ollama_json("prompt", model=FALLBACK_MODEL, timeout=0.25)

    assert observed_timeouts == [0.25]


def test_ollama_malformed_response_raises_unavailable_error(monkeypatch):
    class MalformedResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return []

    monkeypatch.setattr(
        "app.services.rag.httpx.post",
        lambda *_args, **_kwargs: MalformedResponse(),
    )

    with pytest.raises(AssistantUnavailableError):
        call_ollama_json("prompt", model=FALLBACK_MODEL)
