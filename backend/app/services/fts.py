"""PostgreSQL Full-Text Search (tsvector + ts_rank_cd) service for legal chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.contracts import VerificationStatus
from app.services.chunker import LegalChunk


@dataclass
class FTSHit:
    """Ranked keyword search result from PostgreSQL FTS or in-memory fallback."""

    chunk_id: str
    source_type: str
    citation: str
    authority: str
    jurisdiction: str
    status: VerificationStatus
    source_url: str
    excerpt: str
    fts_score: float


FTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS legal_chunks (
    chunk_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    citation TEXT NOT NULL,
    authority TEXT NOT NULL,
    jurisdiction TEXT NOT NULL DEFAULT 'Pakistan',
    status TEXT NOT NULL DEFAULT 'unverified',
    source_url TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(citation, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(authority, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(body, '')), 'C')
    ) STORED
);
CREATE INDEX IF NOT EXISTS idx_legal_chunks_tsv ON legal_chunks USING GIN (tsv);
"""


def ensure_fts_schema(db: Session) -> None:
    """Create the legal_chunks table and GIN tsvector index if not present."""
    for stmt in FTS_TABLE_DDL.strip().split(";"):
        clean_stmt = stmt.strip()
        if clean_stmt:
            db.execute(text(clean_stmt))
    db.commit()


def upsert_chunks_for_fts(db: Session, chunks: list[LegalChunk]) -> int:
    """Insert or update chunk records in PostgreSQL so their tsvector column stays indexed."""
    if not chunks:
        return 0

    upsert_sql = text(
        """
        INSERT INTO legal_chunks (
            chunk_id, source_type, citation, authority, jurisdiction, status, source_url, body
        )
        VALUES (
            :chunk_id, :source_type, :citation, :authority, :jurisdiction, :status, :source_url, :body
        )
        ON CONFLICT (chunk_id) DO UPDATE SET
            source_type = EXCLUDED.source_type,
            citation = EXCLUDED.citation,
            authority = EXCLUDED.authority,
            jurisdiction = EXCLUDED.jurisdiction,
            status = EXCLUDED.status,
            source_url = EXCLUDED.source_url,
            body = EXCLUDED.body;
        """
    )
    for chunk in chunks:
        db.execute(
            upsert_sql,
            {
                "chunk_id": chunk.chunk_id,
                "source_type": chunk.source_type,
                "citation": chunk.citation,
                "authority": chunk.authority,
                "jurisdiction": chunk.jurisdiction,
                "status": chunk.status,
                "source_url": chunk.source_url,
                "body": chunk.text,
            },
        )
    db.commit()
    return len(chunks)


def search_fts_postgres(
    db: Session,
    query: str,
    *,
    limit: int = 10,
    verified_only: bool = False,
) -> list[FTSHit]:
    """Query PostgreSQL GIN tsvector index using websearch_to_tsquery and ts_rank_cd."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    status_filter = "AND status = 'verified'" if verified_only else ""
    sql = text(
        f"""
        SELECT
            chunk_id,
            source_type,
            citation,
            authority,
            jurisdiction,
            status,
            source_url,
            left(body, 400) AS excerpt,
            ts_rank_cd(tsv, websearch_to_tsquery('english', :q)) AS rank
        FROM legal_chunks
        WHERE tsv @@ websearch_to_tsquery('english', :q)
        {status_filter}
        ORDER BY rank DESC
        LIMIT :limit;
        """
    )
    rows = db.execute(sql, {"q": cleaned_query, "limit": limit}).mappings().all()
    return [
        FTSHit(
            chunk_id=row["chunk_id"],
            source_type=row["source_type"],
            citation=row["citation"],
            authority=row["authority"],
            jurisdiction=row["jurisdiction"],
            status=row["status"],
            source_url=row["source_url"],
            excerpt=row["excerpt"],
            fts_score=float(row["rank"]),
        )
        for row in rows
    ]


def search_fts_memory(
    chunks: list[LegalChunk],
    query: str,
    *,
    limit: int = 10,
    verified_only: bool = False,
) -> list[FTSHit]:
    """Deterministic lexical fallback for local testing without PostgreSQL."""
    terms = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 1]
    if not terms:
        return []

    hits: list[FTSHit] = []
    for chunk in chunks:
        if verified_only and chunk.status != "verified":
            continue
        haystack = f"{chunk.citation} {chunk.authority} {chunk.text}".lower()
        citation_lower = chunk.citation.lower()
        score = 0.0
        for term in terms:
            if term in citation_lower:
                score += 2.0
            score += float(haystack.count(term))
        if score > 0:
            hits.append(
                FTSHit(
                    chunk_id=chunk.chunk_id,
                    source_type=chunk.source_type,
                    citation=chunk.citation,
                    authority=chunk.authority,
                    jurisdiction=chunk.jurisdiction,
                    status=chunk.status,
                    source_url=chunk.source_url,
                    excerpt=chunk.text[:400],
                    fts_score=score,
                )
            )

    hits.sort(key=lambda h: h.fts_score, reverse=True)
    return hits[:limit]
