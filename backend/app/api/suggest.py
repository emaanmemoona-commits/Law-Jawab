"""
GET /search/suggest?q=...  — autocomplete for the search box (Person B lane).

The Trie is built ONCE from data/seed/*.json the first time someone types,
then every keystroke is answered from memory in well under a millisecond.

main.py: include this router BEFORE the stubs router, so it replaces the
Day-1 stub of the same path:
    from app.api.suggest import router as suggest_router
    app.include_router(suggest_router, prefix="/api")
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from fastapi import APIRouter, Query

from app.services.ingestion import DATA_DIR
from app.services.trie import Trie, build_trie

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/search", tags=["search"])

SEED_DIR = Path(os.getenv("SEED_DIR", str(DATA_DIR / "seed")))
_trie: Trie | None = None
_lock = threading.Lock()


def _read(name: str) -> list:
    path = SEED_DIR / name
    if not path.exists():
        logger.warning("Autocomplete: %s not found, skipping", path)
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def reload_trie() -> Trie:
    """(Re)build the Trie from the seed files. Call after loading new data."""
    global _trie
    terms_path = SEED_DIR / "legal_terms.txt"
    terms = terms_path.read_text(encoding="utf-8").splitlines() if terms_path.exists() else []
    with _lock:
        _trie = build_trie(_read("provisions.json"), _read("judgments.json"), terms)
    logger.info("Autocomplete Trie built with %d suggestions", len(_trie))
    return _trie


def get_trie() -> Trie:
    return _trie if _trie is not None else reload_trie()


@router.get("/suggest")
def suggest(
    q: str = Query(..., min_length=1, max_length=100, description="what the user has typed so far"),
    limit: int = Query(8, ge=1, le=20),
) -> dict:
    """Return up to `limit` suggestions that start with what the user typed."""
    results = get_trie().search(q, limit=limit)
    return {
        "query": q,
        # same shape as the Day-1 stub (a list of strings), so the frontend keeps working
        "suggestions": [s.label for s in results],
        # richer version for the UI: kind ("provision"/"judgment"/"term") and id to open
        "items": [s.to_dict() for s in results],
    }
