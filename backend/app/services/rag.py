"""Grounded RAG orchestration service for Law-Jawab (Ollama + Hybrid Retrieval + Validator)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.contracts import AskResponse
from app.services.chunker import LegalChunk, estimate_tokens
from app.services.citation_validator import (
    ValidationReport,
    validate_and_sanitize_response,
)
from app.services.retrieval import (
    RetrievalResult,
    hybrid_search_memory,
    hybrid_search_postgres,
)

OLLAMA_GENERATE_URL = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
PRIMARY_MODEL = settings.OLLAMA_MODEL
FALLBACK_MODEL = settings.OLLAMA_FALLBACK_MODEL
DEFAULT_INDEX_PATH = Path(__file__).resolve().parents[3] / "data" / "embeddings_index.json"
logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are Law-Jawab, an AI legal research assistant for Pakistani law. "
    "Answer strictly using ONLY the provided EVIDENCE_PACK. Never invent section numbers, "
    "citations, or quotes. Cite chunk_ids in square brackets like [CrPC-497]. "
    "If the EVIDENCE_PACK lacks sufficient authority, set 'insufficient_authority': true. "
    "Return ONLY valid JSON with keys: 'insufficient_authority', 'summary', "
    "'applicable_provisions' (list of {'chunk_id'}), 'supporting_judgments' (list of {'chunk_id'}), "
    "'contrary_judgments' (list of {'chunk_id'}), 'reasoning', 'uncertainty_notes'."
)
MODEL_TIMEOUT_SECONDS = 30.0


class AssistantTimeoutError(RuntimeError):
    """Raised when all configured local model attempts time out."""


class AssistantUnavailableError(RuntimeError):
    """Raised when local model generation fails for a non-timeout reason."""


def load_local_index(index_path: Path = DEFAULT_INDEX_PATH) -> tuple[list[LegalChunk], list[list[float]]]:
    """Load precomputed chunks and 384-d vectors from data/embeddings_index.json."""
    if not index_path.exists():
        return [], []
    raw_items = json.loads(index_path.read_text(encoding="utf-8"))
    chunks: list[LegalChunk] = []
    vectors: list[list[float]] = []
    for item in raw_items:
        chunks.append(
            LegalChunk(
                chunk_id=item["chunk_id"],
                source_type=item["source_type"],
                citation=item["citation"],
                authority=item["authority"],
                jurisdiction=item.get("jurisdiction", "Pakistan"),
                status=item.get("status", "unverified"),
                source_url=item.get("source_url", ""),
                text=item["text"],
                token_estimate=estimate_tokens(item["text"]),
            )
        )
        vectors.append(item["embedding"])
    return chunks, vectors


def format_evidence_pack(results: list[RetrievalResult]) -> str:
    """Format retrieved chunks into a closed-book prompt block."""
    return "\n".join(
        f"--- CHUNK [{r.chunk_id}] ---\n"
        f"Citation: {r.citation}\nAuthority: {r.authority}\n"
        f"Jurisdiction: {r.jurisdiction} | Status: {r.status}\nText: {r.text}\n"
        for r in results
    )


def call_ollama_json(prompt: str, *, model: str = PRIMARY_MODEL, timeout: float = 90.0) -> dict[str, Any]:
    """Call local Ollama /api/generate with JSON output format and automatic 3B fallback."""
    models_to_try = [model] if model == FALLBACK_MODEL else [model, FALLBACK_MODEL]
    last_err: Exception | None = None
    for candidate_model in models_to_try:
        try:
            resp = httpx.post(
                OLLAMA_GENERATE_URL,
                json={"model": candidate_model, "system": SYSTEM_PROMPT, "prompt": prompt, "format": "json", "stream": False},
                timeout=timeout,
            )
            resp.raise_for_status()
            response_body = resp.json()
            if not isinstance(response_body, dict):
                raise TypeError("The model response body must be a JSON object.")
            model_response = response_body.get("response")
            if not isinstance(model_response, str):
                raise TypeError("The model response must be a JSON string.")
            result = json.loads(model_response or "{}")
            if not isinstance(result, dict):
                raise TypeError("The model response must be a JSON object.")
            return result
        except httpx.TimeoutException as exc:
            last_err = exc
        except (httpx.HTTPError, json.JSONDecodeError, TypeError, ValueError) as exc:
            last_err = exc
    if isinstance(last_err, httpx.TimeoutException):
        raise AssistantTimeoutError("The local assistant timed out.") from last_err
    raise AssistantUnavailableError("The local assistant is unavailable.") from last_err


def answer_legal_question(
    question: str,
    *,
    db: Session | None = None,
    verified_only: bool = False,
    top_k: int = 5,
    model_timeout: float = MODEL_TIMEOUT_SECONDS,
    llm_fn: Any = None,
) -> tuple[AskResponse, ValidationReport]:
    """End-to-end grounded RAG pipeline: Retrieve -> Prompt -> Generate -> Validate."""
    evidence: list[RetrievalResult] = []
    if db is not None:
        try:
            evidence = hybrid_search_postgres(db, question, top_k=top_k, verified_only=verified_only)
        except SQLAlchemyError:
            db.rollback()
            logger.exception("PostgreSQL retrieval failed; falling back to the local index.")
            evidence = []

    if not evidence:
        chunks, vectors = load_local_index()
        if chunks:
            evidence = hybrid_search_memory(chunks, vectors, question, top_k=top_k, verified_only=verified_only)

    if not evidence:
        return validate_and_sanitize_response({"insufficient_authority": True}, [])

    prompt = f"EVIDENCE_PACK:\n{format_evidence_pack(evidence)}\n\nUSER_QUESTION: {question}"
    raw_json = (
        call_ollama_json(prompt, timeout=model_timeout)
        if llm_fn is None
        else llm_fn(prompt)
    )

    return validate_and_sanitize_response(raw_json, evidence)
