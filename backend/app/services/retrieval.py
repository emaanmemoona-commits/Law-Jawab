"""Hybrid retrieval service combining PostgreSQL FTS and 384-d pgvector cosine search."""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.contracts import CitationRef, VerificationStatus
from app.services.chunker import LegalChunk
from app.services.fts import search_fts_memory, search_fts_postgres

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384
RRF_K = 60
_EMBEDDER: Any = None
_PROVISION_TOKEN_RE = re.compile(
    r"\b(?:section|sec|article|art|pld|scmr)?\s*([0-9]{1,4}[A-Za-z]?)\b",
    re.IGNORECASE,
)

@dataclass
class RetrievalResult:
    chunk_id: str
    source_type: str
    citation: str
    authority: str
    jurisdiction: str
    status: VerificationStatus
    source_url: str
    text: str
    hybrid_score: float
    fts_rank: int | None = None
    vector_rank: int | None = None

    def to_citation_ref(self, max_chars: int = 320) -> CitationRef:
        excerpt = self.text[:max_chars].strip() + ("..." if len(self.text) > max_chars else "")
        return CitationRef(chunk_id=self.chunk_id, citation=self.citation, authority=self.authority, status=self.status, source_url=self.source_url, excerpt=excerpt)

def _hash_embedding(text_in: str, dim: int = EMBEDDING_DIM) -> list[float]:
    vec = [0.0] * dim
    for tok in text_in.lower().split():
        d = hashlib.sha256(tok.encode("utf-8")).digest()
        vec[int.from_bytes(d[:4], "big") % dim] += 1.0 if d[4] % 2 == 0 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]

def embed_texts(texts: list[str], *, allow_fallback: bool = True) -> list[list[float]]:
    global _EMBEDDER
    if not texts:
        return []
    try:
        if _EMBEDDER is None:
            from sentence_transformers import SentenceTransformer
            _EMBEDDER = SentenceTransformer(EMBEDDING_MODEL_NAME)
        return [r.tolist() for r in _EMBEDDER.encode(texts, normalize_embeddings=True)]
    except ImportError:
        if not allow_fallback:
            raise
        return [_hash_embedding(t) for t in texts]

def _status_mult(status: VerificationStatus) -> float:
    return {"verified": 1.25, "needs_review": 0.9, "superseded": 0.0}.get(status, 1.0)


def _identifier_boost(query: str, chunk_id: str, citation: str) -> float:
    """Boost chunks whose section/article/citation number explicitly matches the query."""
    query_numbers = {
        match.upper()
        for match in _PROVISION_TOKEN_RE.findall(query)
        if len(match) >= 2
    }
    if not query_numbers:
        return 1.0

    chunk_id_upper = chunk_id.upper()
    citation_upper = citation.upper()
    for number in query_numbers:
        if re.search(rf"(?:^|\-){re.escape(number)}(?:$|\-)", chunk_id_upper):
            return 1.85
        if f" {number}" in citation_upper:
            return 1.85
    return 1.0


def reciprocal_rank_fusion(
    *,
    candidates: dict[str, dict[str, Any]],
    fts_order: list[str],
    vec_order: list[str],
    query: str = "",
    k: int = RRF_K,
    top_k: int = 5,
) -> list[RetrievalResult]:
    f_ranks = {c: i for i, c in enumerate(fts_order, 1)}
    v_ranks = {c: i for i, c in enumerate(vec_order, 1)}
    fused: list[RetrievalResult] = []
    for cid, m in candidates.items():
        mult = _status_mult(m["status"])
        if mult <= 0.0:
            continue
        fr, vr = f_ranks.get(cid), v_ranks.get(cid)
        score = ((1.0 / (k + fr)) if fr else 0.0) + ((1.0 / (k + vr)) if vr else 0.0)
        boost = _identifier_boost(query, cid, m["citation"])
        final = score * mult * boost
        if final > 0.0:
            fused.append(
                RetrievalResult(
                    chunk_id=cid,
                    source_type=m["source_type"],
                    citation=m["citation"],
                    authority=m["authority"],
                    jurisdiction=m["jurisdiction"],
                    status=m["status"],
                    source_url=m["source_url"],
                    text=m["text"],
                    hybrid_score=round(final, 6),
                    fts_rank=fr,
                    vector_rank=vr,
                )
            )
    fused.sort(key=lambda r: r.hybrid_score, reverse=True)
    return fused[:top_k]

def hybrid_search_postgres(db: Session, query: str, *, top_k: int = 5, verified_only: bool = False) -> list[RetrievalResult]:
    q = query.strip()
    if not q:
        return []
    fts_hits = search_fts_postgres(db, q, limit=25, verified_only=verified_only)
    q_vec = "[" + ",".join(f"{x:.6f}" for x in embed_texts([q])[0]) + "]"
    status_sql = "AND status = 'verified'" if verified_only else "AND status != 'superseded'"
    vec_rows = (
        db.execute(
            text(
                f"SELECT chunk_id, source_type, citation, authority, jurisdiction, status, source_url, text "
                f"FROM legal_chunks WHERE embedding IS NOT NULL {status_sql} "
                "ORDER BY embedding <=> CAST(:qv AS vector) LIMIT 25;"
            ),
            {"qv": q_vec},
        )
        .mappings()
        .all()
    )
    cands = {r["chunk_id"]: dict(r) for r in vec_rows}
    missing = [h.chunk_id for h in fts_hits if h.chunk_id not in cands]
    if missing:
        rows = (
            db.execute(
                text(
                    "SELECT chunk_id, source_type, citation, authority, jurisdiction, status, source_url, text "
                    "FROM legal_chunks WHERE chunk_id = ANY(:ids);"
                ),
                {"ids": missing},
            )
            .mappings()
            .all()
        )
        for r in rows:
            cands[r["chunk_id"]] = dict(r)
    return reciprocal_rank_fusion(
        candidates=cands,
        fts_order=[hit.chunk_id for hit in fts_hits],
        vec_order=[row["chunk_id"] for row in vec_rows],
        query=q,
        top_k=top_k,
    )


def hybrid_search_memory(
    chunks: list[LegalChunk],
    embeddings: list[list[float]],
    query: str,
    *,
    top_k: int = 5,
    verified_only: bool = False,
) -> list[RetrievalResult]:
    q = query.strip()
    if not q or not chunks:
        return []
    fts_hits = search_fts_memory(chunks, q, limit=30, verified_only=verified_only)
    q_vec = embed_texts([q])[0]
    cands: dict[str, dict[str, Any]] = {}
    scored: list[tuple[str, float]] = []
    for c, emb in zip(chunks, embeddings, strict=True):
        if c.status == "superseded" or (verified_only and c.status != "verified"):
            continue
        cands[c.chunk_id] = {
            "source_type": c.source_type,
            "citation": c.citation,
            "authority": c.authority,
            "jurisdiction": c.jurisdiction,
            "status": c.status,
            "source_url": c.source_url,
            "text": c.text,
        }
        scored.append((c.chunk_id, float(sum(x * y for x, y in zip(q_vec, emb, strict=True)))))
    scored.sort(key=lambda p: p[1], reverse=True)
    return reciprocal_rank_fusion(
        candidates=cands,
        fts_order=[hit.chunk_id for hit in fts_hits],
        vec_order=[chunk_id for chunk_id, _ in scored[:30]],
        query=q,
        top_k=top_k,
    )
