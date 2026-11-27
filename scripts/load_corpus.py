"""
Step C of the corpus pipeline: load data/seed/*.json into PostgreSQL.

It does NOT create tables — Person A owns the schema (Alembic).
Instead it READS the real tables from the database ("reflection") and
fills whichever columns exist, using the common names below. If a
required column is missing it stops and tells you exactly what to ask
Person A. Safe to run twice: rows that already exist are skipped.

Usage (from the repo root, with the database running):
    set DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/lawjawab   (Windows cmd)
    $env:DATABASE_URL="postgresql+psycopg://..."                              (PowerShell)
    python scripts/load_corpus.py --dry-run     # show the plan, change nothing
    python scripts/load_corpus.py               # really load
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

import _paths  # noqa: F401
from _paths import SEED_DIR

try:
    from sqlalchemy import MetaData, create_engine, select
    from sqlalchemy.exc import IntegrityError
except ImportError:
    sys.exit("SQLAlchemy is not installed: pip install sqlalchemy psycopg[binary]")

# logical field -> possible real column names (first one that exists wins)
COLUMN_CHOICES: dict[str, dict[str, list[str]]] = {
    "documents": {
        "sha256": ["sha256", "file_hash", "hash"],
        "original_filename": ["original_filename", "filename", "file_name", "title"],
        "stored_filename": ["stored_filename", "storage_path", "file_path", "path"],
        "mime_type": ["mime_type", "content_type"],
        "size_bytes": ["size_bytes", "file_size", "size"],
        "kind": ["kind", "doc_type", "document_type", "type"],
        "status": ["status", "verification_status"],
        "official_url": ["source_url", "official_url", "url"],
        "retrieved_on": ["retrieved_on", "retrieved_at", "retrieval_date"],
    },
    "document_pages": {
        "document_id": ["document_id"],
        "page_number": ["page_number", "page_no", "page"],
        "text": ["text", "content", "page_text"],
        "method": ["extraction_method", "method"],
        "ocr_confidence": ["ocr_confidence", "confidence"],
    },
    "laws": {
        "title": ["title", "name"],
        "short_name": ["short_name", "short_title", "code", "abbreviation"],
        "status": ["status", "verification_status"],
        "official_url": ["source_url", "official_url", "url"],
        "retrieved_on": ["retrieved_on", "retrieved_at", "retrieval_date"],
        "document_id": ["document_id"],
    },
    "provisions": {
        "law_id": ["law_id"],
        "number": ["number", "section_number", "provision_number", "article_number"],
        "heading": ["heading", "title"],
        "text": ["text", "body", "content"],
        "order": ["order_index", "position", "sort_order", "order"],
        "status": ["status", "verification_status"],
        "label": ["label", "citation"],
    },
    "judgments": {
        "title": ["title", "case_title", "name"],
        "citation": ["citation", "reported_citation"],
        "court": ["court", "court_name"],
        "case_number": ["case_number", "case_no"],
        "decision_date": ["decision_date", "decided_on", "judgment_date", "date"],
        "bench": ["bench", "judges"],
        "petitioner": ["petitioner", "appellant", "party_a"],
        "respondent": ["respondent", "party_b"],
        "full_text": ["full_text", "text", "content", "body"],
        "status": ["status", "verification_status"],
        "official_url": ["source_url", "official_url", "url"],
        "document_id": ["document_id"],
    },
}

# These logical fields MUST land somewhere or the data is useless.
MUST_HAVE = {
    "documents": ["sha256"], "document_pages": ["document_id", "page_number", "text"],
    "laws": ["title"], "provisions": ["law_id", "number", "text"], "judgments": ["title"],
}


def load_json(name: str) -> list[dict]:
    path = SEED_DIR / name
    if not path.exists():
        sys.exit(f"Missing {path}. Run scripts/parse_corpus.py first.")
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_columns(tables) -> dict[str, dict[str, str]]:
    """Map our field names to the real column names; stop with a clear message if needed."""
    mapping: dict[str, dict[str, str]] = {}
    problems: list[str] = []
    for table_name, fields in COLUMN_CHOICES.items():
        if table_name not in tables:
            problems.append(f"table '{table_name}' does not exist")
            continue
        real_cols = set(tables[table_name].columns.keys())
        mapping[table_name] = {}
        for logical, options in fields.items():
            col = next((c for c in options if c in real_cols), None)
            if col:
                mapping[table_name][logical] = col
            elif logical in MUST_HAVE[table_name]:
                problems.append(f"'{table_name}' needs a column for {logical} (one of {options})")
    if problems:
        print("Cannot load yet. Ask Person A about:")
        for p in problems:
            print("  -", p)
        sys.exit(2)
    return mapping


def convert(value, column):
    """Turn JSON values into what the column expects (dates, lists, text)."""
    if value is None:
        return None
    type_name = type(column.type).__name__.lower()
    if isinstance(value, list):
        return value if "array" in type_name or "json" in type_name else ", ".join(map(str, value))
    if ("date" in type_name or "timestamp" in type_name) and isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            return parsed.date() if type_name == "date" else parsed
        except ValueError:
            return None
    return value


def build_row(table, mapping: dict[str, str], item: dict, extra: dict | None = None) -> dict:
    row = {}
    merged = {**item, **(extra or {})}
    for logical, col in mapping.items():
        if logical in merged:
            row[col] = convert(merged[logical], table.columns[col])
    return row


def check_required(table, row: dict, label: str) -> None:
    """Fail early (with a helpful message) if a NOT NULL column has no value."""
    for col in table.columns:
        needs_value = (not col.nullable and col.server_default is None
                       and col.default is None and not col.primary_key)
        if needs_value and row.get(col.name) is None:
            sys.exit(f"Column '{table.name}.{col.name}' is required but we have no value "
                     f"for it ({label}). Ask Person A to give it a default or make it nullable.")


def insert_returning_id(conn, table, row: dict):
    """Insert one row and give back its new primary-key id."""
    pk = next(iter(table.primary_key.columns))
    try:
        return conn.execute(table.insert().values(**row).returning(pk)).scalar_one()
    except IntegrityError as exc:
        sys.exit(f"Could not insert into {table.name}: {exc.orig}\n"
                 f"If '{pk.name}' has no default, ask Person A to add one "
                 f"(SERIAL/identity or gen_random_uuid()).")


def find_existing(conn, table, where: dict):
    pk = next(iter(table.primary_key.columns))
    query = select(pk)
    for col, value in where.items():
        query = query.where(table.columns[col] == value)
    return conn.execute(query.limit(1)).scalar()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="show what would happen; change nothing")
    args = parser.parse_args()

    url = os.getenv("DATABASE_URL")
    if not url:
        sys.exit("Set DATABASE_URL first (see the top of this file).")

    engine = create_engine(url)
    meta = MetaData()
    meta.reflect(engine, only=lambda name, _: name in COLUMN_CHOICES)
    tables = meta.tables
    cols = resolve_columns(tables)

    documents, laws = load_json("documents.json"), load_json("laws.json")
    provisions, judgments = load_json("provisions.json"), load_json("judgments.json")
    print(f"Plan: {len(documents)} documents, {len(laws)} laws, "
          f"{len(provisions)} provisions, {len(judgments)} judgments")
    if args.dry_run:
        for t, m in cols.items():
            print(f"  {t}: {m}")
        print("Dry run only. Nothing changed.")
        return 0

    counts = {k: [0, 0] for k in ("documents", "laws", "provisions", "judgments")}  # [added, skipped]
    with engine.begin() as conn:  # one transaction: all or nothing
        doc_ids: dict[str, object] = {}
        T = tables["documents"]
        for doc in documents:
            existing = find_existing(conn, T, {cols["documents"]["sha256"]: doc["sha256"]})
            if existing is not None:
                doc_ids[doc["id"]] = existing
                counts["documents"][1] += 1
                continue
            row = build_row(T, cols["documents"], doc)
            check_required(T, row, doc["original_filename"])
            doc_ids[doc["id"]] = insert_returning_id(conn, T, row)
            P = tables["document_pages"]
            for page in doc["pages"]:
                prow = build_row(P, cols["document_pages"], page, {"document_id": doc_ids[doc["id"]]})
                check_required(P, prow, f"page {page['page_number']}")
                conn.execute(P.insert().values(**prow))
            counts["documents"][0] += 1

        law_ids: dict[str, object] = {}
        T = tables["laws"]
        for law in laws:
            existing = find_existing(conn, T, {cols["laws"]["title"]: law["title"]})
            if existing is not None:
                law_ids[law["id"]] = existing
                counts["laws"][1] += 1
                continue
            row = build_row(T, cols["laws"], law, {"document_id": doc_ids.get(law.get("document_id"))})
            check_required(T, row, law["title"])
            law_ids[law["id"]] = insert_returning_id(conn, T, row)
            counts["laws"][0] += 1

        T = tables["provisions"]
        for prov in provisions:
            law_db_id = law_ids[prov["law_id"]]
            where = {cols["provisions"]["law_id"]: law_db_id, cols["provisions"]["number"]: prov["number"]}
            if find_existing(conn, T, where) is not None:
                counts["provisions"][1] += 1
                continue
            row = build_row(T, cols["provisions"], prov, {"law_id": law_db_id})
            check_required(T, row, prov["label"])
            conn.execute(T.insert().values(**row))
            counts["provisions"][0] += 1

        T = tables["judgments"]
        for judg in judgments:
            if find_existing(conn, T, {cols["judgments"]["title"]: judg["title"]}) is not None:
                counts["judgments"][1] += 1
                continue
            row = build_row(T, cols["judgments"], judg, {"document_id": doc_ids.get(judg.get("document_id"))})
            check_required(T, row, judg["title"])
            conn.execute(T.insert().values(**row))
            counts["judgments"][0] += 1

    for name, (added, skipped) in counts.items():
        print(f"{name:12} added {added:4}   already there {skipped:4}")
    print("Everything is loaded as 'unverified'. Next: team QA marks checked rows 'verified'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
