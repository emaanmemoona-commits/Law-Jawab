"""Deterministic post-generation citation and quote validator for Law-Jawab."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.schemas.contracts import AskResponse, CitationRef
from app.services.retrieval import RetrievalResult

INSUFFICIENT_MSG = "Insufficient authority found in the verified corpus to answer this question."
DISCLAIMER_NOTE = "Research & decision-support only; not formal legal advice."
_INLINE_TAG_RE = re.compile(r"\[([A-Za-z0-9_\-\.]+)\]")
_QUOTE_RE = re.compile(r'"([^"]{25,})"')


@dataclass
class ValidationReport:
    is_valid: bool
    invalid_chunk_ids: list[str] = field(default_factory=list)
    unverified_quotes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _resolve_chunk_id(raw_cid: str, evidence_map: dict[str, RetrievalResult]) -> str | None:
    """Resolve exact chunk_id or parent provision ID (e.g., CrPC-497 -> CrPC-497-p1) in evidence."""
    if raw_cid in evidence_map:
        return raw_cid
    prefix = f"{raw_cid}-p"
    for ev_id in evidence_map:
        if ev_id.startswith(prefix):
            return ev_id
    return None


def validate_and_sanitize_response(
    raw_payload: dict,
    evidence: list[RetrievalResult],
) -> tuple[AskResponse, ValidationReport]:
    """Verify every cited chunk_id and verbatim quote strictly exists in retrieved evidence."""
    evidence_map: dict[str, RetrievalResult] = {item.chunk_id: item for item in evidence}
    report = ValidationReport(is_valid=True)

    if not evidence_map or raw_payload.get("insufficient_authority") is True:
        return (
            AskResponse(
                summary=INSUFFICIENT_MSG,
                applicable_provisions=[],
                supporting_judgments=[],
                contrary_judgments=[],
                reasoning="No verified authority in the retrieved evidence pack supports a grounded legal conclusion.",
                uncertainty_notes=DISCLAIMER_NOTE,
                sources=[],
            ),
            report,
        )

    def _filter_refs(raw_list: list | None) -> list[CitationRef]:
        verified_refs: list[CitationRef] = []
        seen: set[str] = set()
        for entry in raw_list or []:
            raw_cid = str(entry.get("chunk_id", "")).strip() if isinstance(entry, dict) else ""
            if not raw_cid:
                continue
            resolved = _resolve_chunk_id(raw_cid, evidence_map)
            if resolved is None:
                report.is_valid = False
                report.invalid_chunk_ids.append(raw_cid)
                continue
            if resolved not in seen:
                seen.add(resolved)
                verified_refs.append(evidence_map[resolved].to_citation_ref())
        return verified_refs

    applicable = _filter_refs(raw_payload.get("applicable_provisions"))
    supporting = _filter_refs(raw_payload.get("supporting_judgments"))
    contrary = _filter_refs(raw_payload.get("contrary_judgments"))

    summary = str(raw_payload.get("summary", "")).strip()
    reasoning = str(raw_payload.get("reasoning", "")).strip()

    for field_text in (summary, reasoning):
        for match in _INLINE_TAG_RE.findall(field_text):
            resolved = _resolve_chunk_id(match, evidence_map)
            if resolved is None:
                report.is_valid = False
                if match not in report.invalid_chunk_ids:
                    report.invalid_chunk_ids.append(match)
                summary = summary.replace(f"[{match}]", "[UNVERIFIED-REMOVED]")
                reasoning = reasoning.replace(f"[{match}]", "[UNVERIFIED-REMOVED]")
            elif resolved != match:
                summary = summary.replace(f"[{match}]", f"[{resolved}]")
                reasoning = reasoning.replace(f"[{match}]", f"[{resolved}]")

    corpus_blob = " ".join(_normalize_ws(ev.text) for ev in evidence)
    for field_text in (summary, reasoning):
        for quote in _QUOTE_RE.findall(field_text):
            if _normalize_ws(quote) not in corpus_blob:
                report.is_valid = False
                report.unverified_quotes.append(quote)

    combined_sources: list[CitationRef] = []
    seen_src: set[str] = set()
    for ref in [*applicable, *supporting, *contrary]:
        if ref.chunk_id not in seen_src:
            seen_src.add(ref.chunk_id)
            combined_sources.append(ref)

    if not combined_sources and evidence:
        for ev in evidence:
            base_id, _, _ = ev.chunk_id.partition("-p")
            if ev.chunk_id in summary or ev.chunk_id in reasoning or base_id in summary or base_id in reasoning:
                combined_sources.append(ev.to_citation_ref())

    if not combined_sources:
        return (
            AskResponse(
                summary=INSUFFICIENT_MSG,
                applicable_provisions=[],
                supporting_judgments=[],
                contrary_judgments=[],
                reasoning="Generated output could not be linked to any retrieved chunk ID.",
                uncertainty_notes=DISCLAIMER_NOTE,
                sources=[],
            ),
            report,
        )

    notes_parts: list[str] = []
    existing_note = str(raw_payload.get("uncertainty_notes") or "").strip()
    if existing_note:
        notes_parts.append(existing_note)
    if any(s.status != "verified" for s in combined_sources):
        notes_parts.append("Warning: One or more cited authorities are marked unverified/needs_review.")
    if report.invalid_chunk_ids:
        notes_parts.append(f"Removed ungrounded citation IDs: {', '.join(report.invalid_chunk_ids)}.")
    if report.unverified_quotes:
        notes_parts.append("Warning: Quoted text could not be matched verbatim against retrieved excerpts.")
    notes_parts.append(DISCLAIMER_NOTE)

    return (
        AskResponse(
            summary=summary or INSUFFICIENT_MSG,
            applicable_provisions=applicable,
            supporting_judgments=supporting,
            contrary_judgments=contrary,
            reasoning=reasoning,
            uncertainty_notes=" ".join(notes_parts),
            sources=combined_sources,
        ),
        report,
    )
