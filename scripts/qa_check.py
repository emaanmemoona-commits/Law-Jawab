"""
Day-3 QA: a human checks key provisions against the official PDFs.

For each of the 20 demo-critical provisions it shows the parsed number,
heading and text, and the PDF page where it was found. You open that PDF
page, compare, and answer:

    y = matches the official text  -> status "verified"
    n = something is wrong         -> status "needs_review" (you type what)
    s = skip for now

Answers go to data/verified.csv. Then run scripts/parse_corpus.py so the
statuses reach provisions.json, corpus.json and the autocomplete.

Usage (from the repo root):
    python scripts/qa_check.py                      # one question at a time
    python scripts/qa_check.py --list               # table of what is left, with PDF page links
    python scripts/qa_check.py --answers "ppc-378=y, ppc-379=n:wrong heading, qso-117=s" --name Waqas
"""

from __future__ import annotations

import argparse
import json
import re
import sys

import _paths  # noqa: F401
from _paths import RAW_DIR, SEED_DIR

from app.services.verification import load_statuses, record_check

# The 20 provisions the demo relies on most (bail, FIR, core offences,
# fundamental rights, writs, evidence, contract, family).
KEY_PROVISIONS = [
    "crpc-154", "crpc-496", "crpc-497", "crpc-498", "crpc-561a",
    "ppc-302", "ppc-378", "ppc-379", "ppc-406", "ppc-420",
    "constitution-9", "constitution-10", "constitution-10a", "constitution-25",
    "constitution-184", "constitution-199",
    "qso-117", "qso-129", "contract-act-10", "mflo-7",
]


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def find_page(provision: dict, pages: list[dict]) -> int | None:
    """Page whose text contains the start of this provision's body."""
    probe = squash(provision.get("text", ""))[:45]
    if len(probe) < 15:
        return None
    for page in pages:
        if probe in squash(page.get("text", "")):
            return page["page_number"]
    return None


def load_library():
    try:
        provisions = {p["id"]: p for p in json.loads((SEED_DIR / "provisions.json").read_text(encoding="utf-8"))}
        laws = {law["id"]: law for law in json.loads((SEED_DIR / "laws.json").read_text(encoding="utf-8"))}
        docs = {d["id"]: d for d in json.loads((SEED_DIR / "documents.json").read_text(encoding="utf-8"))}
    except FileNotFoundError as exc:
        sys.exit(f"Missing {exc.filename}. Run scripts/parse_corpus.py first.")
    return provisions, laws, docs


def pdf_link(provisions, laws, docs, item_id: str) -> tuple[str, int | None]:
    """file:///...pdf#page=N opens the PDF at that page (Ctrl+click in the terminal)."""
    prov = provisions[item_id]
    doc = docs.get(laws.get(prov["law_id"], {}).get("document_id", ""), {})
    page = find_page(prov, doc.get("pages", []))
    path = (RAW_DIR / doc.get("original_filename", "?")).resolve().as_uri()
    return path + (f"#page={page}" if page else ""), page


def list_remaining() -> int:
    provisions, laws, docs = load_library()
    done = load_statuses()
    left = [i for i in KEY_PROVISIONS if i not in done]
    if not left:
        print("All 20 key provisions are checked.")
        return 0
    print(f"{len(left)} left to check. Ctrl+click a link to open the PDF at that page.\n")
    print(f"{'ID':18} {'SECTION':26} {'PAGE':>5}  HEADING")
    print("-" * 100)
    for item_id in left:
        if item_id not in provisions:
            print(f"{item_id:18} {'(not found by parser)':26}")
            continue
        prov = provisions[item_id]
        link, page = pdf_link(provisions, laws, docs, item_id)
        print(f"{item_id:18} {prov['label']:26} {page or '?':>5}  {prov['heading'][:45]}")
        print(f"{'':18} {link}")
    print("\nThen record all answers in one line, for example:")
    print('  python scripts/qa_check.py --name Waqas --answers "' + ", ".join(f"{i}=y" for i in left[:3]) + ', ..."')
    print("  y = matches, n = wrong (add  :reason), s = skip")
    return 0


def record_answers(answers: str, name: str) -> int:
    provisions, _, _ = load_library()
    counts = {"verified": 0, "needs_review": 0, "skipped": 0}
    for part in [a.strip() for a in answers.split(",") if a.strip()]:
        if "=" not in part:
            print(f"  ? '{part}' - use id=y / id=n:reason / id=s")
            continue
        item_id, answer = (x.strip() for x in part.split("=", 1))
        choice, _, reason = answer.partition(":")
        choice = choice.strip().lower()
        if item_id not in provisions and choice != "n":
            print(f"  ? {item_id}: not in the parsed data (check the id)")
            continue
        if choice == "y":
            record_check(item_id, "verified", name, "checked via table mode")
            counts["verified"] += 1
        elif choice == "n":
            record_check(item_id, "needs_review", name, reason.strip() or "does not match")
            counts["needs_review"] += 1
        else:
            counts["skipped"] += 1
        print(f"  {item_id}: {choice}")
    print(f"Saved: {counts['verified']} verified, {counts['needs_review']} need review, {counts['skipped']} skipped.")
    print("Next: python scripts/parse_corpus.py")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Check key provisions against the official PDFs")
    parser.add_argument("--list", action="store_true", help="show what is left as a table with PDF links")
    parser.add_argument("--answers", help='e.g. "ppc-378=y, ppc-379=n:wrong heading, qso-117=s"')
    parser.add_argument("--name", default="Person B", help="who checked (saved with each answer)")
    args = parser.parse_args()
    if args.list:
        return list_remaining()
    if args.answers:
        return record_answers(args.answers, args.name)

    try:
        provisions = {p["id"]: p for p in json.loads((SEED_DIR / "provisions.json").read_text(encoding="utf-8"))}
        laws = {law["id"]: law for law in json.loads((SEED_DIR / "laws.json").read_text(encoding="utf-8"))}
        docs = {d["id"]: d for d in json.loads((SEED_DIR / "documents.json").read_text(encoding="utf-8"))}
    except FileNotFoundError as exc:
        sys.exit(f"Missing {exc.filename}. Run scripts/parse_corpus.py first.")

    done = load_statuses()
    checker = input("Your name (saved with each check): ").strip() or "Person B"
    counts = {"verified": 0, "needs_review": 0, "skipped": 0, "missing": 0}

    for n, item_id in enumerate(KEY_PROVISIONS, start=1):
        print("\n" + "=" * 78)
        prov = provisions.get(item_id)
        if prov is None:
            print(f"[{n}/20] {item_id}: NOT FOUND in the parsed data (parser missed it).")
            if input("Mark as needs_review? [y/n]: ").strip().lower() == "y":
                record_check(item_id, "needs_review", checker, "not found by parser")
                counts["needs_review"] += 1
            else:
                counts["missing"] += 1
            continue
        if item_id in done:
            print(f"[{n}/20] {prov['label']}: already checked ({done[item_id]['status']}), skipping.")
            continue

        law = laws.get(prov["law_id"], {})
        doc = docs.get(law.get("document_id", ""), {})
        page = find_page(prov, doc.get("pages", []))
        pdf = RAW_DIR / doc.get("original_filename", "?")
        print(f"[{n}/20] {prov['label']}")
        print(f"Heading : {prov['heading']}")
        print(f"Open    : {pdf}" + (f"  ->  page {page}" if page else "  (page not found; use Ctrl+F)"))
        print("-" * 78)
        text = prov["text"]
        print(text[:700] + (" ..." if len(text) > 700 else ""))
        print("-" * 78)
        answer = input("Matches the official PDF? [y]es / [n]o / [s]kip: ").strip().lower()
        if answer == "y":
            record_check(item_id, "verified", checker, f"matches {pdf.name}" + (f" p.{page}" if page else ""))
            counts["verified"] += 1
        elif answer == "n":
            note = input("What is wrong (short)? ").strip()
            record_check(item_id, "needs_review", checker, note or "does not match")
            counts["needs_review"] += 1
        else:
            counts["skipped"] += 1

    print("\n" + "=" * 78)
    print(f"Done: {counts['verified']} verified, {counts['needs_review']} need review, "
          f"{counts['skipped']} skipped, {counts['missing']} not found.")
    print("Next: python scripts/parse_corpus.py  (applies these statuses everywhere)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        # Every answer is saved the moment you give it, so stopping is safe.
        print("\nStopped. Your answers so far are saved; run again to continue where you left off.")
        raise SystemExit(0) from None
