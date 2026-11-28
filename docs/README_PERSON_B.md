## Data & Ingestion (Person B)

The Legal Library is only as trustworthy as the data inside it. This part of
Law-Jawab collects official Pakistani legal sources and turns them into clean,
structured, traceable records.

### Corpus built (Nov 27–28, 2026)

| Source | Result |
|---|---|
| Constitution of Pakistan, 1973 (Ministry of Law & Justice, up to 27th Amendment) | 300 articles |
| Pakistan Penal Code, 1860 | 622 sections |
| Code of Criminal Procedure, 1898 | 502 sections |
| Qanun-e-Shahadat Order, 1984 | 166 articles |
| Contract Act, 1872 | 195 sections |
| Muslim Family Laws Ordinance, 1961 | 13 sections |
| Supreme Court judgments (scp.gov.pk) | 5: 3 bail, 1 khula, 1 FIR quashing |

**Total: 1,798 provisions + 5 judgments**, every one linked to its official
source in `data/sources.csv` and marked `unverified` until a teammate checks it.

### What it does

| Piece | File | What it does |
|---|---|---|
| Ingestion pipeline | `backend/app/services/ingestion.py` | Validates every file three ways (extension, MIME type, magic bytes) plus a size limit. Blocks duplicates with a SHA-256 fingerprint, stores the untouched original under a random server-side name, and extracts text page by page. |
| OCR fallback | `backend/app/services/ocr.py` | Pages with no digital text (scanned paper) are read with Tesseract OCR. Each page records its OCR confidence (0–100), and pages under 60 are flagged for review. |
| Legal parser | `backend/app/services/parsing.py` | Splits statutes into sections/articles (number, heading, text, provisos, explanations). It skips the table of contents using a Longest Increasing Subsequence over section numbers. For judgments it extracts court, case number, date, bench, parties, own citation and cited cases. It never guesses: missing fields stay empty. |
| Citation detector | `backend/app/services/citations.py` | Finds references like `Section 497 Cr.P.C.`, `u/s 302 PPC`, `Article 10-A`, `sections 496 to 498`, `PLD 2020 SC 1`, `2021 SCMR 1234` and links them to Legal Library entries. Unknown references are never given a fake link. |
| Autocomplete | `backend/app/services/trie.py`, `backend/app/api/suggest.py` | An in-memory Trie (prefix tree) behind `GET /api/search/suggest`. Lookup time depends on what was typed, not on library size. Top results are picked with a heap, and verified sources rank first. |
| Admin ingestion | `backend/app/api/admin_ingestion.py` | `POST /api/admin/sources/upload` (background processing), `GET /api/admin/ingestion` (status, failures, duplicates, OCR confidence). Locks to the Admin role automatically once `require_role` is merged. |
| Corpus scripts | `scripts/ingest_folder.py` → `scripts/parse_corpus.py` | Batch pipeline: raw files → extracted text (`data/extracted/`) → reviewable JSON (`data/seed/`) and `data/processed/corpus.json`, which `scripts/build_embeddings.py` (AI & Retrieval lane) chunks and embeds. Everything is `unverified` until a teammate checks it against the official source. |
| Human verification (QA) | `scripts/qa_check.py`, `backend/app/services/verification.py` | A teammate checks the 20 demo-critical provisions against the official PDF page (the script shows which page). Answers are logged in `data/verified.csv` (who, when, note) and become `verified` / `needs_review` everywhere: seed files, corpus and autocomplete ranking. |
| Verification queue | `backend/app/api/verification.py` | `GET /api/admin/verification-queue` lists what still needs checking (filter by status, law, kind). `PATCH /api/admin/verification/{id}` records a check. |
| Document Analyzer | `backend/app/api/documents.py`, `backend/app/services/document_analyzer.py` | `POST /api/documents/upload`: a user's case file is validated, extracted (OCR if scanned), and every statute/case reference is detected and linked to the Legal Library. `GET /api/documents/{id}` returns the saved analysis. |
| Treatment flags | `data/treatments.csv` | Per demo judgment: treatment (`followed` / `distinguished` / `overruled` / `not_yet_considered`) and outcome (e.g. "bail granted"), carried into `judgments.json` and the corpus. |
| Corpus hand-off | `backend/app/services/corpus_export.py` | Rebuilds each statute as `Section N. Heading.` blocks so the retrieval chunker makes exactly one chunk per section (`CrPC-497`). Tested against the real chunker. |
| DB loader (when tables exist) | `scripts/load_corpus.py` | Loads `data/seed/` into the `laws`, `provisions`, `judgments`, `documents` and `document_pages` tables by reading the real schema. Safe to re-run. |

### Run it

```bash
pip install -r backend/requirements.txt
# Tesseract OCR must be installed (Windows: UB Mannheim build; Docker: apt-get install tesseract-ocr)
python scripts/ingest_folder.py     # reads data/raw/
python scripts/parse_corpus.py      # writes data/seed/*.json + review report
python scripts/build_embeddings.py # AI lane: chunk + embed corpus.json
cd backend && python -m pytest -q
```

### Data sources

All documents were downloaded by hand from official portals and logged in
`data/sources.csv` (title, official URL, retrieval date, court/act, notes):
Pakistan Code (pakistancode.gov.pk), Supreme Court of Pakistan
(supremecourt.gov.pk), Lahore High Court (lhc.gov.pk), and Sindh High Court
case law (caselaw.shc.gov.pk). No automated scraping was used.

### Libraries used (disclosure)

pdfplumber, python-docx, pytesseract + Tesseract OCR, Pillow, FastAPI,
python-multipart, SQLAlchemy, psycopg, pytest, reportlab (tests only).
Python standard library: hashlib (SHA-256), heapq, bisect, re.
An AI coding assistant (Claude) was used to help write and test this code.

### Known gaps (honest list)

- A few Constitution articles printed with unusual margin layouts (e.g. Art. 6, 58)
  are not split out yet; their text is kept inside the neighbouring article.
- Gaps in CrPC/PPC/Contract Act numbering are mostly genuine repeals/omissions
  (e.g. CrPC 10–27 omitted in 2001; Contract Act 76–123 moved to the Sale of Goods Act).
- The judgments are recent and unreported, so they are identified by case number
  (e.g. "Criminal Petition No. 813 of 2026") rather than a law-report citation.
- Seeded demo users and the demo workspace depend on the auth and workspace
  endpoints (Backend lane); the DB loader (`scripts/load_corpus.py`) runs as soon as
  the `laws`/`provisions`/`judgments` tables exist.
- Recent 2026 judgments have not yet been cited by later courts, so their treatment
  is honestly `not_yet_considered` unless a later judgment says otherwise.
- Admin ingestion routes lock to the Admin role automatically once
  `app.core.dependencies.require_role` is merged; until then the server logs a warning.

### Phase 2 (not in this MVP)

Automated crawlers and source monitoring, judgment treatment flags
(followed / distinguished / overruled) for the full corpus, Urdu-text OCR,
and amendment tracking.
