"""
Step B of the corpus pipeline: turn extracted text into structured JSON.

Reads data/sources.csv (your tracking sheet) + data/extracted/*.json
and writes reviewable files to data/seed/:

    laws.json        one entry per statute
    provisions.json  every section/article (status "unverified")
    judgments.json   judgment metadata + full text
    documents.json   file-level info (hash, pages, OCR confidence)

and the hand-off file for Person C's build_embeddings.py:

    data/processed/corpus.json

It also prints a REVIEW REPORT: how many sections each law produced and
any missing numbers, so you know exactly what to check by eye.

Usage (from the repo root):
    python scripts/parse_corpus.py
"""

from __future__ import annotations

import csv
import json
import re
import sys

import _paths  # noqa: F401
from _paths import EXTRACTED_DIR, PROCESSED_DIR, REGISTRY, SEED_DIR, SOURCES_CSV
from app.services.corpus_export import build_corpus
from app.services.ingestion import IngestionRegistry
from app.services.parsing import parse_judgment, parse_statute
from app.services.verification import apply_statuses, load_statuses

REQUIRED_COLUMNS = {"filename", "kind", "title", "short_name", "official_url", "retrieved_on"}
TREATMENTS_CSV = SEED_DIR.parent / "treatments.csv"
ALLOWED_TREATMENTS = {"followed", "distinguished", "overruled", "not_yet_considered"}


def load_treatments() -> dict[str, dict]:
    """data/treatments.csv: filename,treatment,outcome,note (optional file)."""
    if not TREATMENTS_CSV.exists():
        return {}
    with open(TREATMENTS_CSV, newline="", encoding="utf-8-sig") as fh:
        return {r["filename"].strip(): r for r in csv.DictReader(fh) if r.get("filename")}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_sources() -> list[dict]:
    if not SOURCES_CSV.exists():
        sys.exit(f"Missing {SOURCES_CSV}. Copy data/sources_template.csv to data/sources.csv and fill it.")
    with open(SOURCES_CSV, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    missing = REQUIRED_COLUMNS - set(rows[0].keys() if rows else [])
    if missing:
        sys.exit(f"sources.csv is missing columns: {sorted(missing)}")
    return rows


def find_processed(registry: IngestionRegistry, filename: str) -> dict | None:
    for job in registry.list_jobs():
        if job.get("original_filename") == filename and job.get("status") == "done":
            path = EXTRACTED_DIR / f"{job['sha256']}.json"
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
    return None


def gaps(numbers: list[str]) -> list[int]:
    """Whole numbers missing between the first and last section found."""
    ints = sorted({int(re.match(r"\d+", n).group()) for n in numbers if re.match(r"\d+", n)})
    if not ints:
        return []
    present = set(ints)
    return [n for n in range(ints[0], ints[-1] + 1) if n not in present]


def main() -> int:
    registry = IngestionRegistry(REGISTRY)
    sources = load_sources()
    laws, provisions, judgments, documents = [], [], [], []
    problems: list[str] = []

    print("REVIEW REPORT")
    print("=" * 70)
    for row in sources:
        name = row["filename"].strip()
        kind = row["kind"].strip().lower()
        processed = find_processed(registry, name)
        if not processed:
            problems.append(f"{name}: not ingested yet (run scripts/ingest_folder.py) or filename typo")
            continue

        text = "\n".join(p["text"] for p in processed["pages"] if p["text"])
        source_info = {
            "official_url": row["official_url"].strip(),
            "retrieved_on": row["retrieved_on"].strip(),
            "notes": row.get("notes", "").strip(),
        }
        documents.append({
            "id": processed["sha256"][:16], "sha256": processed["sha256"],
            "original_filename": name, "stored_filename": processed["stored_filename"],
            "mime_type": processed["mime_type"], "size_bytes": processed["size_bytes"],
            "kind": kind, "status": "unverified", **source_info,
            "pages": processed["pages"],
        })

        if kind == "statute":
            short = row["short_name"].strip()
            law_id = slug(short)
            parsed = parse_statute(text, short)
            laws.append({
                "id": law_id, "title": row["title"].strip(), "short_name": short,
                "document_id": processed["sha256"][:16], "status": "unverified", **source_info,
            })
            for prov in parsed:
                item = prov.to_dict()
                item["id"] = f"{law_id}-{slug(prov.number)}"
                item["law_id"] = law_id
                provisions.append(item)
            missing = gaps([p.number for p in parsed])
            print(f"[statute] {short:16} {len(parsed):4} sections"
                  + (f" | missing numbers (check!): {missing[:15]}{' ...' if len(missing) > 15 else ''}" if missing else ""))
            if not parsed:
                problems.append(f"{name}: parser found 0 sections — open the PDF and check its format")

        elif kind == "judgment":
            meta = parse_judgment(text)
            item = meta.to_dict()
            item.update({
                "id": processed["sha256"][:12], "document_id": processed["sha256"][:16],
                "court": item["court"] or row.get("court_or_act", "").strip() or None,
                "title": item["title"] or row["title"].strip(),
                "full_text": text, "source_filename": name, **source_info,
            })
            judgments.append(item)
            empty = [k for k in ("citation", "court", "decision_date", "case_number") if not item.get(k)]
            print(f"[judgment] {item['title'][:45]:45}"
                  + (f" | not found: {', '.join(empty)}" if empty else " | all fields found"))
        else:
            problems.append(f"{name}: kind must be 'statute' or 'judgment', got '{kind}'")

    # Human checks (data/verified.csv) and treatment flags (data/treatments.csv)
    statuses = load_statuses()
    n_prov = apply_statuses(provisions, statuses)
    n_judg = apply_statuses(judgments, statuses)
    treatments = load_treatments()
    for j in judgments:
        t = treatments.get(j.get("source_filename", ""))
        if t:
            value = (t.get("treatment") or "").strip()
            if value and value not in ALLOWED_TREATMENTS:
                problems.append(f"treatments.csv: '{value}' for {j['source_filename']} must be one of "
                                f"{sorted(ALLOWED_TREATMENTS)}")
                value = ""
            j["treatment"] = value or None
            j["outcome"] = (t.get("outcome") or "").strip() or None
    verified = sum(1 for p in provisions if p.get("status") == "verified")
    review = sum(1 for p in provisions if p.get("status") == "needs_review")
    print(f"[QA] {verified} provisions verified, {review} need review "
          f"({n_prov + n_judg} human checks applied); {sum(1 for j in judgments if j.get('treatment'))}"
          f" judgments have treatment flags")

    SEED_DIR.mkdir(parents=True, exist_ok=True)
    for fname, data in [("laws.json", laws), ("provisions.json", provisions),
                        ("judgments.json", judgments), ("documents.json", documents)]:
        (SEED_DIR / fname).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    corpus = build_corpus(laws, provisions, judgments)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "corpus.json").write_text(
        json.dumps(corpus, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 70)
    print(f"Wrote {len(corpus)} items to {PROCESSED_DIR / 'corpus.json'} for Person C")
    print(f"Wrote {len(laws)} laws, {len(provisions)} provisions, {len(judgments)} judgments to {SEED_DIR}")
    for p in problems:
        print("PROBLEM:", p)
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
