"""
Trie (prefix tree) for Law-Jawab autocomplete (Person B lane).

How a Trie works (explain this to the judges):
    Imagine a tree where each step down is ONE letter.
        s -> e -> c -> t -> i -> o -> n
    To find every word starting with "sec", walk s -> e -> c (3 steps)
    and everything below that point is an answer. The speed depends on
    how long the typed text is, NOT on how many terms we stored —
    so it stays instant even with thousands of sections and cases.

We store several "aliases" per item so users can type naturally:
    "section 497 crpc", "497 crpc", "crpc 497", "bail" ... all lead to
    the same suggestion "Section 497 CrPC — When bail may be taken ...".

Top results are picked with a heap (priority queue) by weight, so
important items (verified statutes) appear first.
"""

from __future__ import annotations

import heapq
import re
from collections.abc import Iterable
from dataclasses import dataclass, field


def normalize(text: str) -> str:
    """Lowercase, turn punctuation into spaces, squash spaces. 'Cr.P.C.' -> 'crpc'."""
    text = text.lower().replace(".", "")  # "cr.p.c." -> "crpc"
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Suggestion:
    label: str  # what the user sees
    kind: str  # "provision" | "judgment" | "term"
    ref_id: str | None = None  # library id to open when clicked
    weight: float = 1.0  # higher = shown first

    def to_dict(self) -> dict:
        return {"label": self.label, "kind": self.kind, "ref_id": self.ref_id}


@dataclass
class _Node:
    children: dict[str, _Node] = field(default_factory=dict)
    items: list[int] = field(default_factory=list)  # suggestions ending here


class Trie:
    def __init__(self) -> None:
        self._root = _Node()
        self._suggestions: list[Suggestion] = []
        self._by_label: dict[str, int] = {}

    def __len__(self) -> int:
        return len(self._suggestions)

    def insert(self, suggestion: Suggestion, aliases: Iterable[str] = ()) -> None:
        """Add one suggestion, reachable by its label and every alias."""
        if suggestion.label in self._by_label:  # same item twice -> keep one
            idx = self._by_label[suggestion.label]
        else:
            idx = len(self._suggestions)
            self._suggestions.append(suggestion)
            self._by_label[suggestion.label] = idx

        for phrase in {suggestion.label, *aliases}:
            key = normalize(phrase)
            if not key:
                continue
            node = self._root
            for ch in key:
                node = node.children.setdefault(ch, _Node())
            if idx not in node.items:
                node.items.append(idx)

    def _collect(self, node: _Node, limit_scan: int = 5000) -> set[int]:
        """Gather every suggestion under this node (depth-first, with a safety cap)."""
        found: set[int] = set()
        stack = [node]
        while stack and len(found) < limit_scan:
            current = stack.pop()
            found.update(current.items)
            stack.extend(current.children.values())
        return found

    def search(self, prefix: str, limit: int = 8) -> list[Suggestion]:
        """Top `limit` suggestions whose label or alias starts with `prefix`."""
        key = normalize(prefix)
        if not key:
            return []
        node = self._root
        for ch in key:
            node = node.children.get(ch)
            if node is None:
                return []
        candidates = self._collect(node)
        # Whole-word matches first: "bail" should rank "Section 497 CrPC -
        # When bail may be taken" above "Bailee's particular lien".
        whole_word = re.compile(rf"(?:^| ){re.escape(key)}(?: |$)")

        def rank(i: int) -> tuple:
            sug = self._suggestions[i]
            exact = 0 if whole_word.search(normalize(sug.label)) else 1
            return (exact, -sug.weight, len(sug.label), sug.label)

        # A heap (priority queue) picks the best `limit` without sorting everything.
        best = heapq.nsmallest(limit, candidates, key=rank)
        return [self._suggestions[i] for i in best]


# ---------------------------------------------------------------------------
# Building the Trie from our seed data
# ---------------------------------------------------------------------------


def provision_aliases(number: str, act: str, heading: str) -> list[str]:
    kind = "article" if act.lower() == "constitution" else "section"
    short = "art" if kind == "article" else "sec"
    aliases = [
        f"{kind} {number} {act}", f"{short} {number} {act}", f"{number} {act}",
        f"{act} {number}", f"{act} {kind} {number}", f"{kind} {number}", heading,
    ]
    if kind == "section":
        aliases.append(f"u s {number} {act}")
    # Let people find a section by any word in its heading:
    # "When bail may be taken" is also reachable from "bail may be taken".
    words = normalize(heading).split()
    for i, word in enumerate(words):
        if len(word) >= 4:
            aliases.append(" ".join(words[i:]))
    return aliases


def build_trie(
    provisions: Iterable[dict] = (),
    judgments: Iterable[dict] = (),
    terms: Iterable[str] = (),
) -> Trie:
    """
    provisions: dicts with law_short_name, number, heading, (id), (status)
    judgments:  dicts with citation and/or title, (id), (status)
    terms:      plain legal terms like "pre-arrest bail"
    """
    trie = Trie()
    for p in provisions:
        act, number, heading = p["law_short_name"], str(p["number"]), p.get("heading", "")
        kind = "Article" if act.lower() == "constitution" else "Section"
        label = f"{kind} {number} {act}" + (f" — {heading}" if heading else "")
        weight = 3.0 if p.get("status") == "verified" else 2.0
        trie.insert(Suggestion(label, "provision", p.get("id"), weight),
                    provision_aliases(number, act, heading))

    for j in judgments:
        title, cite = j.get("title"), j.get("citation")
        if not (title or cite):
            continue
        label = " — ".join(x for x in (cite, title) if x)
        weight = 2.5 if j.get("status") == "verified" else 1.5
        trie.insert(Suggestion(label, "judgment", j.get("id"), weight),
                    [x for x in (title, cite, j.get("case_number")) if x])

    for term in terms:
        term = term.strip()
        if term and not term.startswith("#"):
            trie.insert(Suggestion(term, "term", None, 1.0))
    return trie
