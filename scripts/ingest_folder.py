"""
Step A of the corpus pipeline: read every file in data/raw/.

For each PDF/DOCX/TXT it: validates it, blocks duplicates (SHA-256),
stores the untouched original, extracts text page by page (OCR for
scanned pages) and writes data/extracted/<sha256>.json.

Usage (from the repo root):
    python scripts/ingest_folder.py            # with OCR
    python scripts/ingest_folder.py --no-ocr   # faster, digital text only
"""

from __future__ import annotations

import argparse
import logging

import _paths  # noqa: F401  (sets up imports)
from _paths import EXTRACTED_DIR, RAW_DIR, REGISTRY, UPLOAD_DIR
from app.services.ingestion import IngestionError, IngestionRegistry, ingest_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest every file in data/raw/")
    parser.add_argument("--no-ocr", action="store_true", help="skip OCR for scanned pages")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    files = sorted(p for p in RAW_DIR.glob("*") if p.is_file() and not p.name.startswith("."))
    if not files:
        print(f"No files found in {RAW_DIR}. Put your downloaded PDFs there first.")
        return 1

    registry = IngestionRegistry(REGISTRY)
    ok = dup = failed = 0
    print(f"{'FILE':45} {'RESULT':10} {'PAGES':>5} {'OCR':>4} {'CONF':>5}")
    print("-" * 75)
    for path in files:
        try:
            result = ingest_path(
                path, registry=registry, upload_dir=UPLOAD_DIR,
                extracted_dir=EXTRACTED_DIR, use_ocr=not args.no_ocr,
            )
            conf = result.avg_ocr_confidence
            print(f"{path.name[:45]:45} {'ok':10} {result.page_count:>5} "
                  f"{result.ocr_pages:>4} {conf if conf is not None else '-':>5}")
            ok += 1
        except IngestionError as exc:
            label = "duplicate" if exc.code == "duplicate" else "FAILED"
            print(f"{path.name[:45]:45} {label:10} {exc.message}")
            dup += exc.code == "duplicate"
            failed += exc.code != "duplicate"

    print("-" * 75)
    print(f"Done: {ok} ingested, {dup} duplicates skipped, {failed} failed.")
    print("Tip: OCR confidence under 60 means check that file by eye before the demo.")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
