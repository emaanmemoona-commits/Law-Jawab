from fastapi.testclient import TestClient

from app.main import app
from app.services.chunker import LegalChunk
from app.services.retrieval import embed_texts

client = TestClient(app)


def test_api_search_assistant_and_case_analysis_endpoints(monkeypatch):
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

    monkeypatch.setattr("app.services.rag.call_ollama_json", fake_ollama)
    monkeypatch.setattr("app.services.case_analysis.call_ollama_json", fake_ollama)

    s_resp = client.get("/api/search", params={"q": "Section 497 bail non-bailable"})
    assert s_resp.status_code == 200
    assert next(iter(s_resp.json()["results"]))["chunk_id"] == "CrPC-497"

    a_resp = client.post("/api/assistant/ask", json={"question": "Can an accused get bail in a non-bailable offence?"})
    assert a_resp.status_code == 200
    assert next(iter(a_resp.json()["sources"]))["chunk_id"] == "CrPC-497"

    c_resp = client.post("/api/cases/analyze", json={"case_text": "Accused arrested without warrant for theft seeks bail."})
    assert c_resp.status_code == 200
    assert next(iter(c_resp.json()["sources"]))["chunk_id"] == "CrPC-497"
