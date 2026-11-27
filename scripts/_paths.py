"""Shared helper: lets scripts import `app.services...` from backend/.

Run every script from the REPO ROOT, e.g.:  python scripts/ingest_folder.py
"""

import sys
from pathlib import Path

# Windows terminals sometimes cannot print special characters; never crash on that.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(errors="replace")
    except AttributeError:
        pass

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

DATA = REPO_ROOT / "data"
RAW_DIR = DATA / "raw"
SEED_DIR = DATA / "seed"
EXTRACTED_DIR = DATA / "extracted"   # one JSON per ingested file (not committed)
PROCESSED_DIR = DATA / "processed"   # corpus.json for Person C's build_embeddings.py
UPLOAD_DIR = DATA / "uploads"
REGISTRY = DATA / "ingestion_registry.json"
SOURCES_CSV = DATA / "sources.csv"
