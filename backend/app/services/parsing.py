"""
Legal parser for Law-Jawab (Person B lane).

A law (statute) arrives as one long block of text. The rest of the app
needs it split into small, labelled pieces:

    "497. When bail may be taken in case of non-bailable offence.
     (1) When any person accused of ... Provided that ..."

becomes

    {"number": "497",
     "heading": "When bail may be taken in case of non-bailable offence",
     "text": "(1) When any person accused of ...",
     "provisos": ["Provided that ..."], ...}

Two parsers live here:
  * parse_statute()  -> list of sections/articles
  * parse_judgment() -> metadata (title, citation, court, date, bench, parties)

Everything produced here is marked "unverified" until a teammate checks
it against the official source.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import asdict, dataclass, field
from datetime import date

# ---------------------------------------------------------------------------
# Shared text cleanup
# ---------------------------------------------------------------------------

_PAGE_FOOTER = re.compile(r"^\s*(page\s+\d+(\s+of\s+\d+)?|\d{1,4})\s*$", re.IGNORECASE)


def clean_legal_text(text: str) -> str:
    """Remove page numbers/footers and squash extra blank lines."""
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if _PAGE_FOOTER.match(line):
            continue
        lines.append(line.rstrip())
    cleaned = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


# ---------------------------------------------------------------------------
# Statute parser
# ---------------------------------------------------------------------------

# A section/article header at the START of a line, e.g.
#   "497. When bail may be taken..."   "10A. Right to fair trial.-"
#   "Section 497. ..."                 "Article 199. ..."   "1[10A. ..."
_HEADER = re.compile(
    r"^[ \t]*(?:\d{1,3}[ \t]*\[|\[)?"  # amendment footnote marker, e.g. "1[10A."
    r"(?:(?:section|sec\.|article|art\.)[ \t]*)?"
    r"(?P<num>\d{1,4}(?:-?[A-Z]{1,2})?)\.[ \t]+(?P<rest>\S.*)$",
    re.MULTILINE,
)

# Printed editions (like the Constitution) put the title in the LEFT MARGIN,
# so after text extraction the margin words come first on the same line:
#   "Safeguards as 10. (1) No person who is arrested shall ..."
_MARGIN_HEADER = re.compile(
    r"^[ \t]*(?P<margin>[A-Za-z\[][A-Za-z ,.;:'\u2019\-()&\[\]]{1,45}?)[ \t]+"
    r"(?:\d{1,3}[ \t]*\[|\[)?"
    r"(?P<num>\d{1,4}(?:-?[A-Z]{1,2})?)\.[ \t]+"
    r"(?P<rest>(?:\(\d+[A-Za-z]?\)|\[|[A-Z]).*)$",
    re.MULTILINE,
)
# Words that end ordinary sentences like "...under Article 10. The ..."
# (a reference, not a header).
_REFERENCE_WORDS = {
    "article", "articles", "section", "sections", "clause", "clauses", "paragraph",
    "paragraphs", "schedule", "part", "chapter", "sub-section", "sub-clause", "rule",
    "rules", "order", "no", "act", "ordinance", "para", "regulation", "item",
}

# Where the heading ends: ".-", ".—", ".__", ":-" or the first full stop.
_HEADING_END = re.compile(r"\s*(?:\.\s*[-–—_]+|:\s*[-–—_]+|\.(?=\s|$))")

_SCHEDULE = re.compile(
    r"^[ \t]*(?:THE[ \t]+)?(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH)?[ \t]*SCHEDULE\b",
    re.MULTILINE,
)

_PROVISO = re.compile(r"(?:^|\n)\s*(Provided(?:\s+further)?\s+that\b.*?)(?=\n\s*(?:Provided|Explanation|Illustration|\(\d+\))|\Z)", re.DOTALL)
_EXPLANATION = re.compile(r"(?:^|\n)\s*(Explanation(?:\s*[IVX\d]+)?\s*[.:\-–—].*?)(?=\n\s*(?:Provided|Explanation|Illustration|\(\d+\))|\Z)", re.DOTALL)


@dataclass
class Provision:
    """One section (or article) of a law."""

    law_short_name: str
    number: str
    heading: str
    text: str
    order: int  # position inside the law, 1, 2, 3...
    provisos: list[str] = field(default_factory=list)
    explanations: list[str] = field(default_factory=list)
    has_illustrations: bool = False
    subsection_count: int = 0
    status: str = "unverified"

    @property
    def label(self) -> str:
        kind = "Article" if self.law_short_name.lower() in {"constitution", "const"} else "Section"
        return f"{kind} {self.number} {self.law_short_name}"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["label"] = self.label
        return data


def _sort_key(number: str) -> tuple[int, str]:
    """'10' -> (10, ''), '10A' -> (10, 'A'), '10-A' -> (10, 'A').  10 < 10A < 11."""
    match = re.match(r"(\d+)-?([A-Z]*)", number.upper())
    return (int(match.group(1)), match.group(2)) if match else (0, number)


def _longest_increasing(keys: list[tuple[int, str]]) -> list[int]:
    """
    Longest Increasing Subsequence (classic algorithm, O(n log n)).

    Why we need it: PDFs from Pakistan Code start with a TABLE OF CONTENTS
    that repeats every section number, and some numbered lists inside
    sections look like headers too. The real sections are the longest run
    of headers whose numbers keep going UP (1, 2, 3 ... 497, 498).
    Returns the indexes of the headers to keep.
    """
    tails: list[tuple[int, str]] = []  # smallest tail of each run length
    tail_idx: list[int] = []
    parent = [-1] * len(keys)
    for i, key in enumerate(keys):
        pos = bisect_left(tails, key)
        if pos == len(tails):
            tails.append(key)
            tail_idx.append(i)
        else:
            tails[pos] = key
            tail_idx[pos] = i
        parent[i] = tail_idx[pos - 1] if pos > 0 else -1
    result: list[int] = []
    i = tail_idx[-1] if tail_idx else -1
    while i != -1:
        result.append(i)
        i = parent[i]
    return result[::-1]


def _number_options(raw: str) -> list[str]:
    """
    A footnote number can get glued onto a section number during text
    extraction: "655. Arrest of vagabonds" is really footnote 6 + section 55.
    So "655" may mean 655, 55 or 5. The LIS step picks whichever fits.
    """
    raw = raw.upper().replace("-", "")
    match = re.match(r"(\d+)([A-Z]*)$", raw)
    if not match:
        return [raw]
    digits, suffix = match.groups()
    options = [raw]
    for cut in (1, 2):
        rest = digits[cut:]
        if rest and not rest.startswith("0"):
            options.append(rest + suffix)
    return options


@dataclass
class _Candidate:
    line_start: int  # where the header's line begins (previous section ends here)
    body_start: int  # where this provision's own text begins
    options: list[str]
    rest: str
    margin: str | None = None  # margin words, for margin-style headers


def _find_candidates(text: str) -> list[_Candidate]:
    found: dict[int, _Candidate] = {}
    for m in _HEADER.finditer(text):
        found[m.start()] = _Candidate(m.start(), m.start("rest"), _number_options(m.group("num")),
                                      m.group("rest"))
    for m in _MARGIN_HEADER.finditer(text):
        if m.start() in found:
            continue
        margin = m.group("margin").strip()
        if margin.split()[-1].lower() in _REFERENCE_WORDS:
            continue  # "... under Article 10. The" is a reference, not a header
        found[m.start()] = _Candidate(m.start(), m.start("rest"), _number_options(m.group("num")),
                                      m.group("rest"), margin)
    return [found[k] for k in sorted(found)]


def _is_contents_line(cand: _Candidate, next_start: int, text_len: int) -> bool:
    """
    A table-of-contents entry is just "<number>. <heading>" with nothing
    after it before the next number. A real one-line section, by contrast,
    has body text after its heading ("8. Gender. The pronoun ...").
    """
    if cand.margin is not None:
        return False
    after = next_start - cand.body_start - len(cand.rest)
    _, remainder = _split_heading(cand.rest)
    return after < 25 and not remainder and len(cand.rest) <= 150


def _choose(cands: list[_Candidate]) -> list[tuple[_Candidate, str]]:
    """
    1. LIS over the printed numbers (drops false headers).
    2. Repair: a header the LIS rejected may be a glued footnote
       ("655." = footnote 6 + section 55). If one of its shorter readings
       fits exactly between its kept neighbours, put it back.
    """
    keys = [_sort_key(c.options[0]) for c in cands]
    kept = _longest_increasing(keys)
    chosen: list[tuple[int, str]] = [(i, cands[i].options[0]) for i in kept]
    kept_set = set(kept)
    for i, cand in enumerate(cands):
        if i in kept_set or len(cand.options) == 1:
            continue
        positions = [ci for ci, _ in chosen]
        at = bisect_left(positions, i)
        low = _sort_key(chosen[at - 1][1]) if at > 0 else (0, "")
        high = _sort_key(chosen[at][1]) if at < len(chosen) else (10**6, "")
        for opt in cand.options[1:]:
            if low < _sort_key(opt) < high:
                chosen.insert(at, (i, opt))
                break
    return [(cands[i], num) for i, num in chosen]


def _split_heading(rest_of_line: str) -> tuple[str, str]:
    """'Theft. Whoever, intending...' -> ('Theft', 'Whoever, intending...')."""
    match = _HEADING_END.search(rest_of_line)
    if match and match.start() <= 200:
        heading = rest_of_line[: match.start()].strip()
        remainder = rest_of_line[match.end():].strip()
        if heading:
            return heading, remainder
    # No clear end: the whole line is the heading (common when the body
    # starts on the next line).
    return rest_of_line.strip().rstrip(".:-–—_ "), ""


def _contents_headings(cands: list[_Candidate]) -> dict[str, str]:
    """Headings from table-of-contents lines, e.g. "10. Safeguards as to arrest and detention.\""""
    headings: dict[str, str] = {}
    for cand in cands:
        heading = cand.rest.strip().rstrip(".:-–—_ ")
        if heading:
            headings.setdefault(cand.options[0], heading)
    return headings


def _plain(word: str) -> str:
    return word.strip(".,;:[]()").lower()


def _strip_margin_words(body: str, heading: str, margin: str) -> str:
    """
    In margin-style editions the rest of the title leaks into the next lines:
        "to arrest and custody without being informed ..."
        "detention."
    Remove those leftover title words from the starts of the next few lines.
    """
    words = heading.replace("—", " ").split()
    used = len(margin.split())
    remaining = words[used:] if words[:used] == margin.split() else []
    if not remaining:
        return body
    lines = body.split("\n")
    out = [lines[0]]
    for line in lines[1:]:
        if remaining:
            line_words = line.split()
            n = 0
            while (n < len(remaining) and n < len(line_words)
                   and _plain(line_words[n]) == _plain(remaining[n])):
                n += 1
            finishes = n == len(remaining)
            if n >= 2 or (n >= 1 and finishes):
                remaining = remaining[n:]
                line = " ".join(line_words[n:])
                if not line:
                    continue
        out.append(line)
    return "\n".join(out)


def parse_statute(text: str, law_short_name: str) -> list[Provision]:
    """
    Split a whole statute into Provision objects.

    Steps:
      1. clean the text
      2. find every line that LOOKS like "<number>. <heading>"
         (at the start of a line, or after margin words)
      3. keep the longest increasing run of numbers (drops the table of
         contents, false headers, and repairs glued footnote numbers)
      4. cut the text between kept headers; stop at the first SCHEDULE
      5. pull out headings, provisos and explanations
    """
    text = clean_legal_text(text)
    all_cands = _find_candidates(text)
    if not all_cands:
        return []

    # Separate table-of-contents lines (keep their headings) from real headers.
    contents_lines, cands = [], []
    for j, cand in enumerate(all_cands):
        nxt = all_cands[j + 1].line_start if j + 1 < len(all_cands) else len(text)
        (contents_lines if _is_contents_line(cand, nxt, len(text)) else cands).append(cand)
    contents = _contents_headings(contents_lines)
    if not cands:
        return []

    chosen = _choose(cands)

    # Schedule trap: many Acts end with a numbered table (the Limitation Act's
    # First Schedule has "articles" 1-183). Those rows can continue the number
    # run after the last real section. A schedule is a SCHEDULE heading after
    # which the numbering RESTARTS (1, 2, 3...); real sections never restart.
    schedule_at = None
    if chosen:
        for sched in _SCHEDULE.finditer(text, chosen[0][0].body_start):
            following = [c for c in all_cands if c.line_start > sched.start()][:5]
            restarts = any(_sort_key(c.options[0])[0] <= 3 for c in following)
            # Schedules sit at the END of a law: a SCHEDULE line that would cut
            # away most sections (e.g. an early mention in the Constitution)
            # is not the real schedule, so keep looking further down.
            kept = sum(1 for c, _ in chosen if c.line_start < sched.start())
            if restarts and kept >= max(3, len(chosen) // 4):
                schedule_at = sched.start()
                break
        if schedule_at is not None:
            chosen = [(c, n) for c, n in chosen if c.line_start < schedule_at]
        else:
            sched = _SCHEDULE.search(text, chosen[-1][0].body_start)
            schedule_at = sched.start() if sched else None

    provisions: list[Provision] = []
    for order, (cand, number) in enumerate(chosen, start=1):
        if order < len(chosen):
            end = chosen[order][0].line_start
        else:
            end = schedule_at if schedule_at is not None else len(text)
        raw_body = text[cand.body_start:end]

        if cand.margin is not None:
            heading = contents.get(number) or cand.margin.rstrip(".")
            body = _strip_margin_words(raw_body, heading, cand.margin)
        else:
            heading, first_line_body = _split_heading(cand.rest)
            if heading == cand.rest.strip().rstrip(".:-–—_ ") and not first_line_body:
                heading = contents.get(number, heading)
            body = first_line_body + "\n" + raw_body[len(cand.rest):]
        body = re.sub(r"[ \t]+", " ", body).strip()

        provisions.append(
            Provision(
                law_short_name=law_short_name,
                number=number,
                heading=heading,
                text=body,
                order=order,
                provisos=[p.strip() for p in _PROVISO.findall(body)],
                explanations=[e.strip() for e in _EXPLANATION.findall(body)],
                has_illustrations=bool(re.search(r"\bIllustrations?\b", body)),
                subsection_count=len(set(re.findall(r"(?:^|\s)\((\d{1,2})\)", body))),
            )
        )
    return provisions


# ---------------------------------------------------------------------------
# Judgment parser
# ---------------------------------------------------------------------------

# Law-report citation, e.g. "PLD 2020 SC 1", "2021 SCMR 1234", "2019 YLR 456"
REPORTERS = r"(?:PLD|SCMR|PCr\.?\s?LJ|YLR|MLD|CLC|CLD|PLC|PTD|NLR|SCP|PLJ|CLJ|GBLR|KLR)"
COURTS_IN_CITATION = r"(?:SC|FSC|Lahore|Lah\.?|Karachi|Kar\.?|Sindh|Peshawar|Pesh\.?|Quetta|Islamabad|Isl\.?|Balochistan|Bal\.?|AJ&K|AJK|GB)"
CITATION_RE = re.compile(
    rf"\b(?:PLD\s+(?P<y1>\d{{4}})\s+(?P<c1>{COURTS_IN_CITATION})\s+(?P<p1>\d{{1,4}})"
    rf"|(?P<y2>\d{{4}})\s+(?P<r2>{REPORTERS})\s+(?:(?P<c2>{COURTS_IN_CITATION})\s+)?(?P<p2>\d{{1,4}}))\b"
)

_COURTS = [
    ("Supreme Court of Pakistan", r"SUPREME\s+COURT\s+OF\s+PAKISTAN"),
    ("Federal Shariat Court", r"FEDERAL\s+SHARIAT\s+COURT"),
    ("Lahore High Court", r"LAHORE\s+HIGH\s+COURT"),
    ("Islamabad High Court", r"ISLAMABAD\s+HIGH\s+COURT"),
    ("Sindh High Court", r"(?:SINDH\s+HIGH\s+COURT|HIGH\s+COURT\s+OF\s+SINDH)"),
    ("Peshawar High Court", r"PESHAWAR\s+HIGH\s+COURT"),
    ("Balochistan High Court", r"(?:BALOCHISTAN\s+HIGH\s+COURT|HIGH\s+COURT\s+OF\s+BALOCHISTAN)"),
]

_CASE_NO = re.compile(
    r"\b((?:Criminal|Civil|Crl\.?|C\.?|Writ|Constitutional|Jail|Family)?\s*"
    r"(?:Petition|Appeal|Misc(?:ellaneous)?\.?|P\.?L\.?A\.?|Revision|Original\s+Petition|W\.?P\.?|"
    r"Bail\s+Application|Crl\.?\s*Misc\.?)"
    r"(?:\s+for\s+leave\s+to\s+appeal)?\s*No\.?\s*[\d\-/,\sA-Z]{1,30}?\s*(?:of|/)\s*\d{4})",
    re.IGNORECASE,
)

_MONTHS = {
    m: i for i, m in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"], start=1)
}
_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
_DATE_WORDS = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + "|".join(_MONTHS) + r"),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_DATE_LABEL = re.compile(
    r"(?:date\s+of\s+(?:hearing|decision|judgment|announcement)|decided\s+on|heard\s+on)\s*[:\-]?\s*",
    re.IGNORECASE,
)
_BENCH = re.compile(
    r"(?:PRESENT|BENCH|CORAM)\s*[:\-]?\s*(.+?)(?=\n\s*\n|(?:CRIMINAL|CIVIL|WRIT|C\.?P\.?|JAIL)\b|\Z)",
    re.IGNORECASE | re.DOTALL,
)
_PARTIES = re.compile(
    r"(?P<a>[^\n]{3,150}?)\s*(?:\.{2,}|…|\s)\s*(?:Petitioners?|Appellants?|Applicants?)\b"
    r".{0,40}?\b(?:versus|vs\.?|v\.)\s*(?P<b>[^\n]{3,150}?)\s*(?:\.{2,}|…|\s)\s*"
    r"Respondents?\b",
    re.IGNORECASE | re.DOTALL,
)
_TITLE_VS = re.compile(r"^\s*([A-Z][^\n]{2,80}?)\s+(?:versus|vs\.?|v\.)\s+([^\n]{2,80})$",
                       re.IGNORECASE | re.MULTILINE)


@dataclass
class JudgmentMeta:
    """Key facts about a court judgment, read from its first page(s)."""

    title: str | None = None
    citation: str | None = None
    court: str | None = None
    case_number: str | None = None
    decision_date: str | None = None  # ISO format YYYY-MM-DD
    bench: list[str] = field(default_factory=list)
    petitioner: str | None = None
    respondent: str | None = None
    cited_cases: list[str] = field(default_factory=list)
    status: str = "unverified"

    def to_dict(self) -> dict:
        return asdict(self)


def _safe_date(day: int, month: int, year: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _find_date(text: str) -> str | None:
    """Prefer a labelled date ('Date of hearing: ...'); else the first date."""
    label = _DATE_LABEL.search(text)
    search_zones = [text[label.end(): label.end() + 60]] if label else []
    search_zones.append(text)
    for zone in search_zones:
        m = _DATE_NUMERIC.search(zone)
        if m:
            found = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if found:
                return found
        m = _DATE_WORDS.search(zone)
        if m:
            found = _safe_date(int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3)))
            if found:
                return found
    return None


def normalize_citation(match: re.Match) -> str:
    """Make every citation look the same: 'PLD 2020 SC 1', '2021 SCMR 1234'."""
    if match.group("y1"):
        return f"PLD {match.group('y1')} {match.group('c1')} {match.group('p1')}"
    reporter = re.sub(r"\s+", "", match.group("r2"))
    reporter = {"PCr.LJ": "PCrLJ", "PCrLJ": "PCrLJ"}.get(reporter, reporter)
    court = f" {match.group('c2')}" if match.group("c2") else ""
    return f"{match.group('y2')} {reporter}{court} {match.group('p2')}"


def parse_judgment(text: str, header_chars: int = 4000) -> JudgmentMeta:
    """
    Read the top of a judgment and fill in what we can find.
    Anything not found stays None — we never guess.
    """
    text = clean_legal_text(text)
    head = text[:header_chars]
    meta = JudgmentMeta()

    for name, pattern in _COURTS:
        if re.search(pattern, head, re.IGNORECASE):
            meta.court = name
            break

    # The judgment's OWN citation (if printed) sits in the header, before
    # the body starts with "JUDGMENT" or "ORDER". Citations after that are
    # cases it refers to, not itself.
    body_start = re.search(r"\n\s*(?:JUDGMENT|ORDER)\s*\n", head)
    header_zone = head[: body_start.start()] if body_start else head[:800]
    first_citation = CITATION_RE.search(header_zone)
    if first_citation:
        meta.citation = normalize_citation(first_citation)

    case_no = _CASE_NO.search(head)
    if case_no:
        meta.case_number = re.sub(r"\s+", " ", case_no.group(1)).strip()

    meta.decision_date = _find_date(head)

    bench = _BENCH.search(head)
    if bench:
        names = re.split(r"\n|,(?=\s*(?:Mr|Mrs|Ms|Justice))", bench.group(1))
        meta.bench = [
            re.sub(r"\s+", " ", n).strip(" ,.")
            for n in names
            if re.search(r"\b(?:J|CJ|Justice)\b", n)
        ][:7]

    parties = _PARTIES.search(head)
    if parties:
        meta.petitioner = re.sub(r"\s+", " ", parties.group("a")).strip(" .:")
        meta.respondent = re.sub(r"\s+", " ", parties.group("b")).strip(" .:")
    else:
        vs = _TITLE_VS.search(head)
        if vs:
            meta.petitioner, meta.respondent = vs.group(1).strip(), vs.group(2).strip()

    if meta.petitioner and meta.respondent:
        meta.title = f"{meta.petitioner} v. {meta.respondent}"

    # Cases this judgment cites (whole text, de-duplicated, own citation removed)
    seen: list[str] = []
    for m in CITATION_RE.finditer(text):
        cite = normalize_citation(m)
        if cite != meta.citation and cite not in seen:
            seen.append(cite)
    meta.cited_cases = seen
    return meta
