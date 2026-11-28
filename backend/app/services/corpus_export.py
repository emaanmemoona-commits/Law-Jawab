"""
Corpus export: the hand-off from Person B (data) to Person C (search & AI).

Person C's scripts/build_embeddings.py reads every JSON file in
data/processed/. Each file must be a LIST of items shaped like:

    statute:  {"source_type": "statute", "short_title": "CrPC",
               "title": "Code of Criminal Procedure, 1898",
               "text": "Section 496. Heading.\\nbody...\\n\\nSection 497. ...",
               "status": "unverified", "source_url": "https://..."}

    judgment: {"source_type": "judgment", "citation": "PLD 2020 SC 1",
               "title": "A v. B", "court": "Supreme Court of Pakistan",
               "text": "full judgment text", "status": "unverified",
               "source_url": "https://..."}

Person C's chunker splits statutes at lines starting with
"Section <no>" / "Article <no>", so we rebuild the statute text in exactly
that shape from our parsed provisions. That keeps one chunk per section,
with chunk IDs like "CrPC-497".
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# A body line that itself starts with "Section 5 ..." would trick the chunker
# into starting a new chunk there, so we indent such lines by two spaces.
_FALSE_BOUNDARY = re.compile(r"(?m)^(?=(?:Section|Sec\.|Article|Art\.|Rule|Order)\s)")

CONSTITUTION_NAMES = {"constitution", "constitution-1973", "constitution 1973"}


def provision_word(short_title: str) -> str:
    """Constitution uses 'Article'; every other law uses 'Section'."""
    return "Article" if short_title.strip().lower() in CONSTITUTION_NAMES else "Section"


def statute_text_for_chunker(short_title: str, provisions: Iterable[dict]) -> str:
    """
    Turn parsed provisions back into clean text, one block per provision:

        Section 497. When bail may be taken in case of non-bailable offence.
        (1) When any person accused of ...
    """
    word = provision_word(short_title)
    blocks = []
    for prov in sorted(provisions, key=lambda p: p.get("order", 0)):
        heading = (prov.get("heading") or "").strip().rstrip(".:-")
        header = f"{word} {prov['number']}." + (f" {heading}." if heading else "")
        body = _FALSE_BOUNDARY.sub("  ", (prov.get("text") or "").strip())
        blocks.append(f"{header}\n{body}" if body else header)
    return "\n\n".join(blocks)


def statute_item(law: dict, provisions: list[dict]) -> dict:
    return {
        "source_type": "statute",
        "short_title": law["short_name"],
        "title": law["title"],
        "text": statute_text_for_chunker(law["short_name"], provisions),
        "status": law.get("status", "unverified"),
        "source_url": law.get("official_url", ""),
        "retrieved_on": law.get("retrieved_on", ""),
        "provision_count": len(provisions),
    }


def provision_item(law: dict, provision: dict) -> dict:
    """
    One corpus item per provision, so each section carries its OWN status:
    a section a teammate verified shows "verified" even if the rest of the
    law is still "unverified". The chunk ID stays the same (e.g. CrPC-497).
    """
    return {
        "source_type": "statute",
        "short_title": law["short_name"],
        "title": law["title"],
        "text": statute_text_for_chunker(law["short_name"], [provision]),
        "status": provision.get("status", law.get("status", "unverified")),
        "source_url": law.get("official_url", ""),
        "provision_id": provision.get("id"),
    }


def judgment_item(judgment: dict) -> dict:
    # Person C's chunker needs a citation string for chunk IDs. If the
    # judgment has no reported citation, fall back to its case number,
    # then its title, so the chunk IDs stay unique and readable.
    citation = judgment.get("citation") or judgment.get("case_number") or judgment["title"]
    return {
        "source_type": "judgment",
        "citation": citation,
        "title": judgment["title"],
        "court": judgment.get("court") or "Unknown court",
        "text": judgment.get("full_text", ""),
        "status": judgment.get("status", "unverified"),
        "source_url": judgment.get("official_url", ""),
        "decision_date": judgment.get("decision_date"),
        "case_number": judgment.get("case_number"),
        "treatment": judgment.get("treatment"),
        "outcome": judgment.get("outcome"),
        "judgment_id": judgment.get("id"),
    }


def build_corpus(laws: list[dict], provisions: list[dict], judgments: list[dict]) -> list[dict]:
    """Everything Person C needs, as one list (written to data/processed/corpus.json)."""
    by_law: dict[str, list[dict]] = {}
    for prov in provisions:
        by_law.setdefault(prov["law_id"], []).append(prov)
    items: list[dict] = []
    for law in laws:
        for prov in sorted(by_law.get(law["id"], []), key=lambda p: p.get("order", 0)):
            items.append(provision_item(law, prov))
    items.extend(judgment_item(j) for j in judgments if j.get("full_text"))
    return items
