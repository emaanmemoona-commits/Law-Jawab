"""Legal document chunking service for Pakistani statutes and court judgments."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.schemas.contracts import VerificationStatus

SourceType = Literal["statute", "judgment"]


@dataclass
class LegalChunk:
    """Normalized chunk unit ready for Full-Text Search indexing and 384-d embedding."""

    chunk_id: str
    source_type: SourceType
    citation: str
    authority: str
    jurisdiction: str
    status: VerificationStatus
    source_url: str
    text: str
    token_estimate: int
    metadata: dict[str, str | int] = field(default_factory=dict)


_STATUTE_BOUNDARY_RE = re.compile(
    r"(?m)^(?=(?:Section|Sec\.|Article|Art\.|Rule|Order)\s+[0-9A-Za-z\-]+[\.\:\-\s])"
)
_SUBSECTION_BOUNDARY_RE = re.compile(r"(?m)^(?=\(\d+[A-Za-z]?\)\s+)")
_JUDGMENT_HEADING_RE = re.compile(
    r"(?mi)^(?=(?:HEADNOTES?|FACTS|ISSUES?|ARGUMENTS|REASONING|DISCUSSION|HELD|HOLDING|ORDER)\s*[:\-]?\s*$)"
)


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~1.3 tokens per whitespace word)."""
    words = text.split()
    return max(1, round(len(words) * 1.3)) if words else 0


def _split_with_overlap(text: str, max_tokens: int = 650, overlap_tokens: int = 80) -> list[str]:
    """Split long prose into word-bounded windows with configurable token overlap."""
    words = text.split()
    if not words:
        return []

    max_words = max(50, int(max_tokens / 1.3))
    overlap_words = max(0, int(overlap_tokens / 1.3))
    step = max(1, max_words - overlap_words)

    if len(words) <= max_words:
        return [" ".join(words)]

    windows: list[str] = []
    for start in range(0, len(words), step):
        slice_words = words[start : start + max_words]
        windows.append(" ".join(slice_words))
        if start + max_words >= len(words):
            break
    return windows


def chunk_statute(
    *,
    short_title: str,
    full_title: str,
    raw_text: str,
    jurisdiction: str = "Pakistan",
    status: VerificationStatus = "unverified",
    source_url: str = "",
    max_tokens: int = 600,
) -> list[LegalChunk]:
    """Chunk a statute strictly on Section/Article boundaries without cutting provisions."""
    cleaned = raw_text.strip()
    if not cleaned:
        return []

    sections = [s.strip() for s in _STATUTE_BOUNDARY_RE.split(cleaned) if s.strip()]
    if not sections:
        sections = [cleaned]

    chunks: list[LegalChunk] = []
    slug_prefix = re.sub(r"[^A-Za-z0-9]+", "-", short_title).strip("-")

    for idx, sec_text in enumerate(sections, start=1):
        header_match = re.match(
            r"^(?:Section|Sec\.|Article|Art\.|Rule|Order)\s+([0-9A-Za-z\-]+)",
            sec_text,
        )
        prov_no = header_match.group(1) if header_match else f"part-{idx}"
        first_line = sec_text.splitlines()[0].strip()
        citation = f"{first_line} ({short_title})" if len(first_line) < 90 else f"Section {prov_no}, {short_title}"
        base_id = f"{slug_prefix}-{prov_no}"

        if estimate_tokens(sec_text) <= max_tokens:
            chunks.append(
                LegalChunk(
                    chunk_id=base_id,
                    source_type="statute",
                    citation=citation,
                    authority=full_title,
                    jurisdiction=jurisdiction,
                    status=status,
                    source_url=source_url,
                    text=sec_text,
                    token_estimate=estimate_tokens(sec_text),
                    metadata={"short_title": short_title, "provision_no": prov_no},
                )
            )
        else:
            subparts = [p.strip() for p in _SUBSECTION_BOUNDARY_RE.split(sec_text) if p.strip()]
            if len(subparts) <= 1:
                subparts = _split_with_overlap(sec_text, max_tokens=max_tokens, overlap_tokens=60)

            for sub_idx, part in enumerate(subparts, start=1):
                chunks.append(
                    LegalChunk(
                        chunk_id=f"{base_id}-p{sub_idx}",
                        source_type="statute",
                        citation=f"{citation} [Part {sub_idx}]",
                        authority=full_title,
                        jurisdiction=jurisdiction,
                        status=status,
                        source_url=source_url,
                        text=part,
                        token_estimate=estimate_tokens(part),
                        metadata={
                            "short_title": short_title,
                            "provision_no": prov_no,
                            "part": sub_idx,
                        },
                    )
                )

    return chunks


def chunk_judgment(
    *,
    citation: str,
    case_title: str,
    court: str,
    raw_text: str,
    jurisdiction: str = "Pakistan",
    status: VerificationStatus = "unverified",
    source_url: str = "",
    target_tokens: int = 650,
    overlap_tokens: int = 80,
) -> list[LegalChunk]:
    """Chunk a judgment into 500-800 token windows with 80-token overlap and citation metadata."""
    cleaned = raw_text.strip()
    if not cleaned:
        return []

    segments = [s.strip() for s in _JUDGMENT_HEADING_RE.split(cleaned) if s.strip()]
    if not segments:
        segments = [cleaned]

    slug_citation = re.sub(r"[^A-Za-z0-9]+", "-", citation).strip("-")
    chunks: list[LegalChunk] = []
    para_counter = 1

    for seg in segments:
        first_line = seg.splitlines()[0].strip().rstrip(":")
        section_label = first_line.upper() if len(first_line) <= 30 else "BODY"
        windows = _split_with_overlap(
            seg,
            max_tokens=target_tokens,
            overlap_tokens=overlap_tokens,
        )
        for win in windows:
            chunk_id = f"{slug_citation}-para-{para_counter}"
            chunks.append(
                LegalChunk(
                    chunk_id=chunk_id,
                    source_type="judgment",
                    citation=f"{citation} (Para {para_counter}, {section_label})",
                    authority=f"{case_title} — {court}",
                    jurisdiction=jurisdiction,
                    status=status,
                    source_url=source_url,
                    text=win,
                    token_estimate=estimate_tokens(win),
                    metadata={
                        "case_citation": citation,
                        "court": court,
                        "segment": section_label,
                        "paragraph_index": para_counter,
                    },
                )
            )
            para_counter += 1

    return chunks
