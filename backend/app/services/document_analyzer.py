"""
Document Analyzer (Person B lane, Day 5).

A user uploads their own case file (an FIR copy, a petition, a judgment).
We:
  1. check it is a real PDF/DOCX/TXT (same 3 locks as admin ingestion)
  2. extract the text (digital first, OCR for scanned pages)
  3. find every statute and case reference in it
  4. link each reference to our Legal Library when we have it

The uploaded text is UNTRUSTED: we only read and search it, never run it
or follow instructions written inside it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from pathlib import Path

from app.services.citations import analyze_text
from app.services.ingestion import (
    DATA_DIR,
    EXTRACTED_DIR,
    UPLOAD_DIR,
    extract_pages,
    save_original,
    validate_file,
)

logger = logging.getLogger(__name__)

SEED_DIR = DATA_DIR / "seed"
_cache: dict[str, tuple[float, list]] = {}
_lock = threading.Lock()


def load_seed(name: str, seed_dir: Path = SEED_DIR) -> list[dict]:
    """Read data/seed/<name>, re-reading only when the file changed."""
    path = Path(seed_dir) / name
    if not path.exists():
        return []
    mtime = path.stat().st_mtime
    with _lock:
        cached = _cache.get(str(path))
        if cached and cached[0] == mtime:
            return cached[1]
        data = json.loads(path.read_text(encoding="utf-8"))
        _cache[str(path)] = (mtime, data)
        return data


def library_index(seed_dir: Path = SEED_DIR) -> dict[str, str]:
    """
    Map citation keys to Legal Library ids:
        "CrPC 497"      -> "crpc-497"
        "PLD 2020 SC 1" -> judgment id
    """
    index: dict[str, str] = {}
    for prov in load_seed("provisions.json", seed_dir):
        index[f"{prov['law_short_name']} {prov['number']}"] = prov["id"]
    for judg in load_seed("judgments.json", seed_dir):
        if judg.get("citation"):
            index[judg["citation"]] = judg["id"]
    return index


def _result_path(document_id: str, results_dir: Path) -> Path:
    return Path(results_dir) / f"analysis_{document_id}.json"


def analyze_upload(
    filename: str,
    data: bytes,
    declared_mime: str | None = None,
    seed_dir: Path = SEED_DIR,
    upload_dir: Path = UPLOAD_DIR,
    results_dir: Path = EXTRACTED_DIR,
    use_ocr: bool = True,
) -> dict:
    """Validate, extract, detect and link citations. Raises IngestionError on a bad file."""
    safe_name = Path(filename).name
    ext, mime = validate_file(safe_name, data, declared_mime)
    document_id = hashlib.sha256(data).hexdigest()[:16]

    # Same file analysed before? Return the saved result instead of redoing OCR.
    saved = _result_path(document_id, results_dir)
    if saved.exists():
        result = json.loads(saved.read_text(encoding="utf-8"))
        result["filename"] = safe_name
        return result

    stored = save_original(data, ext, upload_dir)
    pages = extract_pages(data, ext, use_ocr=use_ocr)
    full_text = "\n\n".join(p.text for p in pages if p.text)
    analysis = analyze_text(full_text, library_index(seed_dir))

    ocr_scores = [p.ocr_confidence for p in pages if p.ocr_confidence is not None]
    result = {
        "document_id": document_id,
        "filename": safe_name,
        "stored_filename": stored,
        "mime_type": mime,
        "status": "completed",
        "page_count": len(pages),
        "ocr_pages": sum(1 for p in pages if p.method == "ocr"),
        "avg_ocr_confidence": round(sum(ocr_scores) / len(ocr_scores), 1) if ocr_scores else None,
        "extracted_citations": analysis["unique_references"],  # same field as the Day-1 stub
        "citations": analysis["citations"],
        "linked_count": analysis["linked_count"],
        "unlinked_count": analysis["unlinked_count"],
        "text_preview": full_text[:1500],
    }
    Path(results_dir).mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Analyzed %s: %d references (%d linked)", safe_name,
                len(result["extracted_citations"]), result["linked_count"])
    return result


def get_analysis(document_id: str, results_dir: Path = EXTRACTED_DIR) -> dict | None:
    """Saved result, or None. The id must be 16 hex characters (no path tricks)."""
    if not re.fullmatch(r"[0-9a-f]{16}", document_id or ""):
        return None
    path = _result_path(document_id, results_dir)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
