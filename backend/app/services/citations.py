"""
Citation detector for Law-Jawab's Document Analyzer (Person B lane).

Give it any text (a user's case file, a judgment, a question) and it finds
every legal reference inside, such as:

    "Section 497 Cr.P.C."     -> statute  CrPC 497
    "u/s 302 PPC"             -> statute  PPC 302
    "Article 10-A"            -> statute  Constitution 10A
    "sections 496 to 498"     -> statute  CrPC 496, 497, 498 (if act named)
    "PLD 2020 SC 1"           -> case     PLD 2020 SC 1

Then link_citations() connects each one to an entry in our Legal Library,
so the UI can make it clickable. Anything we cannot match is returned
with linked=False — we never invent a link.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from app.services.parsing import CITATION_RE, normalize_citation

# Every way people write each law -> one short canonical name.
ACT_ALIASES: dict[str, str] = {
    r"Cr\.?\s?P\.?\s?C\.?|Code\s+of\s+Criminal\s+Procedure(?:,?\s*1898)?": "CrPC",
    r"P\.?\s?P\.?\s?C\.?|Pakistan\s+Penal\s+Code(?:,?\s*1860)?": "PPC",
    r"C\.?\s?P\.?\s?C\.?|Code\s+of\s+Civil\s+Procedure(?:,?\s*1908)?": "CPC",
    r"Q\.?\s?S\.?\s?O\.?|Qanun-?e-?Shahadat(?:\s+Order)?(?:,?\s*1984)?": "QSO",
    r"Contract\s+Act(?:,?\s*1872)?": "Contract Act",
    r"Limitation\s+Act(?:,?\s*1908)?": "Limitation Act",
    r"M\.?\s?F\.?\s?L\.?\s?O\.?|Muslim\s+Family\s+Laws\s+Ordinance(?:,?\s*1961)?": "MFLO",
    r"Family\s+Courts\s+Act(?:,?\s*1964)?": "Family Courts Act",
    r"Constitution(?:\s+of\s+(?:the\s+)?(?:Islamic\s+Republic\s+of\s+)?Pakistan)?(?:,?\s*1973)?": "Constitution",
}
_ACT_PATTERN = "|".join(f"(?:{p})" for p in ACT_ALIASES)
_COMPILED_ALIASES = [(re.compile(rf"^(?:{p})$", re.IGNORECASE), name) for p, name in ACT_ALIASES.items()]

_NUM = r"\d{1,3}(?:-?[A-Z])?"
# "section 497", "sections 496 to 498", "S. 302", "u/s 420", "Article 10-A", "Arts. 4 and 9"
_STATUTE_RE = re.compile(
    rf"(?<![A-Za-z])(?P<kind>sections?|secs?\.|ss?\.|u/s|articles?|arts?\.)\s*"
    rf"(?P<nums>{_NUM}(?:\s*\(\d+\))?(?:\s*(?:,|and|&|to|-)\s*{_NUM}(?:\s*\(\d+\))?)*)"
    rf"(?:\s*(?:of\s+(?:the\s+)?)?(?P<act>{_ACT_PATTERN}))?",
    re.IGNORECASE,
)


@dataclass
class Citation:
    kind: str  # "statute" or "case"
    raw: str  # exactly as written in the text
    start: int  # character position, so the UI can highlight it
    end: int
    act: str | None = None  # for statutes, e.g. "CrPC"
    number: str | None = None  # for statutes, e.g. "497"
    case_citation: str | None = None  # for cases, e.g. "PLD 2020 SC 1"
    linked: bool = False
    library_id: str | None = None

    @property
    def key(self) -> str:
        return self.case_citation if self.kind == "case" else f"{self.act or '?'} {self.number}"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["key"] = self.key
        return data


def canonical_act(raw_act: str | None) -> str | None:
    if not raw_act:
        return None
    cleaned = re.sub(r"\s+", " ", raw_act.strip())
    for pattern, name in _COMPILED_ALIASES:
        if pattern.match(cleaned):
            return name
    return None


def _expand_numbers(nums: str) -> list[str]:
    """'496 to 498' -> 496, 497, 498.   '4, 9 and 10-A' -> 4, 9, 10A."""
    nums = re.sub(r"\(\d+\)", "", nums)  # drop sub-section "(1)"
    result: list[str] = []
    for part in re.split(r"\s*(?:,|and|&)\s*", nums, flags=re.IGNORECASE):
        rng = re.match(r"^(\d+)\s*(?:to|-)\s*(\d+)$", part.strip(), re.IGNORECASE)
        if rng:
            low, high = int(rng.group(1)), int(rng.group(2))
            if 0 < high - low <= 20:  # sanity limit on ranges
                result.extend(str(n) for n in range(low, high + 1))
                continue
        token = part.strip().upper().replace("-", "")
        if re.fullmatch(r"\d{1,3}[A-Z]?", token):
            result.append(token)
    return result


def detect_citations(text: str) -> list[Citation]:
    """Find every statute and case reference in the text, in reading order."""
    found: list[Citation] = []

    for m in _STATUTE_RE.finditer(text):
        is_article = m.group("kind").lower().startswith("art")
        act = canonical_act(m.group("act"))
        if is_article and act is None:
            act = "Constitution"  # "Article 199" in Pakistan almost always means this
        for number in _expand_numbers(m.group("nums")):
            found.append(Citation("statute", m.group(0).strip(), m.start(), m.end(),
                                  act=act, number=number))

    for m in CITATION_RE.finditer(text):
        found.append(Citation("case", m.group(0), m.start(), m.end(),
                              case_citation=normalize_citation(m)))

    found.sort(key=lambda c: (c.start, c.number or ""))
    return found


def link_citations(citations: list[Citation], library_index: dict[str, str]) -> list[Citation]:
    """
    Attach library IDs. `library_index` maps a key to an ID, e.g.
        {"CrPC 497": "prov-123", "PLD 2020 SC 1": "judg-45"}
    Build it from data/seed/*.json or from the database.
    """
    for cite in citations:
        lib_id = library_index.get(cite.key)
        if lib_id:
            cite.linked, cite.library_id = True, lib_id
    return citations


def analyze_text(text: str, library_index: dict[str, str] | None = None) -> dict:
    """One call for the Document Analyzer: detect, link, and summarise."""
    citations = link_citations(detect_citations(text), library_index or {})
    unique = {c.key for c in citations}
    return {
        "citations": [c.to_dict() for c in citations],
        "unique_references": sorted(unique),
        "linked_count": sum(1 for c in citations if c.linked),
        "unlinked_count": sum(1 for c in citations if not c.linked),
    }
