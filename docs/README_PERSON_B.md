## Data & Ingestion (Person B)

The Legal Library is only as trustworthy as the data inside it. This part of
Law-Jawab collects official Pakistani legal sources and turns them into clean,
structured, traceable records.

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

### Phase 2 (not in this MVP)

Automated crawlers and source monitoring, judgment treatment flags
(followed / distinguished / overruled) for the full corpus, Urdu-text OCR,
and amendment tracking.
