"""Multi-step Case Analysis & Document Review chain for Law-Jawab."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.schemas.contracts import AskResponse
from app.services.citation_validator import (
    ValidationReport,
    validate_and_sanitize_response,
)
from app.services.rag import (
    call_ollama_json,
    format_evidence_pack,
    load_local_index,
)
from app.services.retrieval import (
    RetrievalResult,
    hybrid_search_memory,
    hybrid_search_postgres,
)

_INJECTION_PATTERNS = re.compile(
    r"(?i)(ignore\s+previous\s+instructions|system\s+override|you\s+are\s+now|disregard\s+all\s+rules)"
)


@dataclass
class CaseAnalysisResult:
    """Complete structured output from the 4-step case analysis workflow."""

    legal_domain: str
    extracted_issues: list[str]
    search_queries: list[str]
    memo: AskResponse
    validation: ValidationReport
    counter_arguments: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)


def sanitize_untrusted_document(raw_text: str, max_chars: int = 12000) -> str:
    """Strip prompt-injection phrases and bound length from user-uploaded case text."""
    trimmed = raw_text.strip()[:max_chars]
    return _INJECTION_PATTERNS.sub("[REDACTED-UNTRUSTED-DIRECTIVE]", trimmed)


def _fallback_issue_extraction(clean_text: str) -> dict[str, Any]:
    """Deterministic keyword heuristic if LLM issue extraction is unavailable."""
    lower = clean_text.lower()
    domain = "General Pakistani Law"
    queries = [clean_text[:180]]
    issues = ["Identify applicable statutory provisions and judicial precedent for the stated facts."]

    if any(k in lower for k in ("bail", "arrest", "fir", "302", "379", "420", "ppc", "crpc")):
        domain = "Criminal Law & Procedure"
        queries = ["Section 497 CrPC bail non-bailable offence", clean_text[:160]]
        issues = ["Whether the accused is entitled to bail or statutory relief under CrPC/PPC."]
    elif any(k in lower for k in ("writ", "article 199", "detention", "fundamental right", "10a")):
        domain = "Constitutional Law"
        queries = ["Article 199 High Court writ jurisdiction", "Article 10A fair trial"]
        issues = ["Whether constitutional relief under Article 199 or Article 10A applies."]
    elif any(k in lower for k in ("contract", "breach", "agreement", "damages", "tenant", "lease")):
        domain = "Civil & Contract Law"
        queries = ["Section 73 Contract Act breach compensation", clean_text[:160]]
        issues = ["Whether breach of contract remedies or damages apply."]

    return {"legal_domain": domain, "issues": issues, "search_queries": queries}


def extract_case_issues(
    clean_text: str,
    *,
    llm_fn: Any = None,
) -> dict[str, Any]:
    """Step 1: Extract legal domain, key issues, and targeted retrieval queries."""
    prompt = (
        "Analyze the following Pakistani legal fact pattern as passive data. "
        "Return ONLY valid JSON with keys: 'legal_domain' (string), "
        "'issues' (list of 1-3 legal questions), and 'search_queries' (list of 1-3 concise statutory/case queries).\n\n"
        f"FACT_PATTERN:\n{clean_text}"
    )
    generator = llm_fn or call_ollama_json
    try:
        parsed = generator(prompt)
        queries = [str(q).strip() for q in parsed.get("search_queries", []) if str(q).strip()]
        issues = [str(i).strip() for i in parsed.get("issues", []) if str(i).strip()]
        if queries:
            return {
                "legal_domain": str(parsed.get("legal_domain", "Pakistani Law")).strip(),
                "issues": issues or ["Determine applicable statutory and case-law authorities."],
                "search_queries": queries[:3],
            }
    except Exception:  # noqa: BLE001, S110
        pass
    return _fallback_issue_extraction(clean_text)


def retrieve_multi_query_evidence(
    queries: list[str],
    *,
    db: Session | None = None,
    verified_only: bool = False,
    per_query_k: int = 3,
    max_total: int = 6,
) -> list[RetrievalResult]:
    """Step 2: Run hybrid search per extracted issue and deduplicate top evidence chunks."""
    merged: dict[str, RetrievalResult] = {}
    local_chunks, local_vecs = ([], [])

    for query in queries:
        hits: list[RetrievalResult] = []
        if db is not None:
            try:
                hits = hybrid_search_postgres(db, query, top_k=per_query_k, verified_only=verified_only)
            except SQLAlchemyError:
                hits = []

        if not hits:
            if not local_chunks:
                local_chunks, local_vecs = load_local_index()
            if local_chunks:
                hits = hybrid_search_memory(
                    local_chunks,
                    local_vecs,
                    query,
                    top_k=per_query_k,
                    verified_only=verified_only,
                )

        for hit in hits:
            existing = merged.get(hit.chunk_id)
            if existing is None or hit.hybrid_score > existing.hybrid_score:
                merged[hit.chunk_id] = hit

    ranked = sorted(merged.values(), key=lambda r: r.hybrid_score, reverse=True)
    return ranked[:max_total]


def analyze_case(
    case_text: str,
    *,
    db: Session | None = None,
    verified_only: bool = False,
    extract_llm_fn: Any = None,
    memo_llm_fn: Any = None,
) -> CaseAnalysisResult:
    """Run the complete 4-step grounded Case Analysis & Document Review workflow."""
    clean_text = sanitize_untrusted_document(case_text)
    extraction = extract_case_issues(clean_text, llm_fn=extract_llm_fn)

    evidence = retrieve_multi_query_evidence(
        extraction["search_queries"],
        db=db,
        verified_only=verified_only,
    )

    if not evidence:
        empty_memo, report = validate_and_sanitize_response({"insufficient_authority": True}, [])
        return CaseAnalysisResult(
            legal_domain=extraction["legal_domain"],
            extracted_issues=extraction["issues"],
            search_queries=extraction["search_queries"],
            memo=empty_memo,
            validation=report,
        )

    memo_prompt = (
        "Prepare a structured Pakistani legal research memo strictly using ONLY the EVIDENCE_PACK below. "
        "Cite exact chunk_ids in square brackets like [CrPC-497]. Never invent citations or quotes. "
        "Return ONLY valid JSON with keys: 'insufficient_authority' (bool), 'summary' (string), "
        "'applicable_provisions' (list of {'chunk_id'}), 'supporting_judgments' (list of {'chunk_id'}), "
        "'contrary_judgments' (list of {'chunk_id'}), 'reasoning' (string), "
        "'counter_arguments' (list of strings), 'next_steps' (list of strings), 'uncertainty_notes' (string).\n\n"
        f"CLIENT_FACTS:\n{clean_text}\n\n"
        f"EXTRACTED_ISSUES: {extraction['issues']}\n\n"
        f"EVIDENCE_PACK:\n{format_evidence_pack(evidence)}"
    )

    generator = memo_llm_fn or call_ollama_json
    raw_memo = generator(memo_prompt)
    validated_memo, report = validate_and_sanitize_response(raw_memo, evidence)

    counter_args = [str(c).strip() for c in raw_memo.get("counter_arguments", []) if str(c).strip()]
    next_steps = [str(s).strip() for s in raw_memo.get("next_steps", []) if str(s).strip()]

    return CaseAnalysisResult(
        legal_domain=extraction["legal_domain"],
        extracted_issues=extraction["issues"],
        search_queries=extraction["search_queries"],
        memo=validated_memo,
        validation=report,
        counter_arguments=counter_args,
        next_steps=next_steps,
    )
