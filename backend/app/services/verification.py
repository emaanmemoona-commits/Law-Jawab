"""
Verification records for Law-Jawab (Person B lane).

The rule of the project: text that a second person has NOT checked against
the official source must show as "unverified". This module keeps a small
log of human checks in data/verified.csv:

    item_id,status,checked_by,checked_on,note
    crpc-497,verified,Waqas,2026-11-28,matches Pakistan Code PDF page 312
    constitution-6,needs_review,Waqas,2026-11-28,text merged with Art. 5

The LAST row for an item wins, so a mistake is fixed by adding a new row.
scripts/parse_corpus.py applies these statuses to the seed files and the
corpus, and the admin verification queue writes new rows here.
"""

from __future__ import annotations

import csv
import threading
from datetime import date
from pathlib import Path

from app.services.ingestion import DATA_DIR

VERIFIED_CSV = DATA_DIR / "verified.csv"
ALLOWED_STATUSES = {"unverified", "verified", "needs_review", "superseded"}
FIELDS = ["item_id", "status", "checked_by", "checked_on", "note"]

_lock = threading.Lock()


def load_statuses(path: Path = VERIFIED_CSV) -> dict[str, dict]:
    """Return {item_id: latest check row}. Missing file -> no checks yet."""
    path = Path(path)
    if not path.exists():
        return {}
    latest: dict[str, dict] = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            item_id = (row.get("item_id") or "").strip()
            status = (row.get("status") or "").strip()
            if item_id and status in ALLOWED_STATUSES:
                latest[item_id] = row
    return latest


def record_check(
    item_id: str,
    status: str,
    checked_by: str,
    note: str = "",
    path: Path = VERIFIED_CSV,
) -> dict:
    """Append one human check. Raises ValueError for an unknown status."""
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"status must be one of {sorted(ALLOWED_STATUSES)}")
    if not item_id.strip() or not checked_by.strip():
        raise ValueError("item_id and checked_by are required")
    row = {
        "item_id": item_id.strip(),
        "status": status,
        "checked_by": checked_by.strip(),
        "checked_on": date.today().isoformat(),
        "note": note.strip().replace("\n", " "),
    }
    path = Path(path)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerow(row)
    return row


def apply_statuses(items: list[dict], statuses: dict[str, dict]) -> int:
    """Set item["status"] (and who checked it) from the log. Returns how many changed."""
    changed = 0
    for item in items:
        check = statuses.get(item.get("id", ""))
        if check:
            item["status"] = check["status"]
            item["checked_by"] = check.get("checked_by")
            item["checked_on"] = check.get("checked_on")
            changed += 1
    return changed
