# Person B — Tonight's Step-by-Step Guide (Windows)

You are the **Data & Ingestion Lead**. Think of Law-Jawab as a library with a
smart librarian (the AI). **You are the person who fills the shelves with real
books** (laws and court judgments), labels every page, and makes sure no fake
or duplicate book gets in. The search, the AI and the screens all run on what
you put in.

**The code is already written and tested (30 tests pass, including tests against Person C's real chunker).** Tonight your job
is to set it up, feed it real Pakistani legal documents, check the results,
and hand it to the team. Do the steps in order. Each step tells you
**what & why → what to type → what you should see → what to do if it breaks.**

---

## What's in this package

```
backend/app/services/ingestion.py   file checks, SHA-256 duplicate block, text extraction
backend/app/services/ocr.py         reads scanned pages with Tesseract
backend/app/services/parsing.py     splits laws into sections; reads judgment details
backend/app/services/citations.py   finds "Section 497 CrPC", "PLD 2020 SC 1" in any text
backend/app/services/trie.py        autocomplete engine (prefix tree)
backend/app/services/corpus_export.py  writes data/processed/corpus.json for Person C
backend/app/api/suggest.py          GET /search/suggest
backend/app/api/admin_ingestion.py  POST /admin/sources/upload, GET /admin/ingestion
backend/tests/                      30 tests that prove all of the above works
backend/requirements-person-b.txt   5 lines to add to backend/requirements.txt
scripts/ingest_folder.py            Step A: read every file in data/raw/
scripts/parse_corpus.py             Step B: sections/judgments JSON + corpus.json for Person C
scripts/load_corpus.py              later: load into Person A's tables once they exist
data/sources_template.csv           your tracking sheet template
data/seed/legal_terms.txt           legal words for autocomplete
docs/README_PERSON_B.md             paste this into the team README
docs/PERSON_B_GUIDE.md              this guide
```

---

## Tonight's timetable

| Time | Step | Done when… |
|---|---|---|
| 6:30–7:30 PM | 1–2 Install tools, set up the repo, run tests | `30 passed` |
| 7:15–9:30 PM | 3 Download laws and judgments, fill the sheet | ~6 laws + 10–12 judgments logged |
| 9:30–10:15 PM | 4 Ingest all files | Every file says `ok` or `duplicate` |
| 10:15 PM–12:00 AM | 5 Parse and check by eye | Report shows sections for every law |
| 12:00–12:30 AM | 6 Commit and open PR #1 | PR visible on GitHub |
| 12:30–1:30 AM | 7 Hand the corpus to Person C (embeddings) | `build_embeddings.py` collects your chunks |
| 1:30–3:00 AM | 8 Connect the API routes, test at `/docs` | `/api/search/suggest?q=bail` answers |
| 3:00–3:30 AM | 9 Hand the Document Analyzer to Person A/C | Message sent |
| 3:30–5:00 AM | 10 README, demo lines, final PR | Team lead can merge |
| 5:00 AM → | Sleep / buffer | |

**If you fall behind, cut in this order:** step 9 → step 8 (Person A can wire
routes) → fewer judgments. **Never cut:** step 3 (the data), step 5's eye-check,
or step 6 (committing).

---

## Step 0 — Send this message to the team now

> Starting Person B lane tonight. Ingestion, OCR, parser, autocomplete and
> citation detector are ready and tested. @PersonC my parse step writes
> `data/processed/corpus.json` in the exact format your build_embeddings.py
> reads (tested with your chunker: one chunk per section, e.g. CrPC-497).
> My short titles are CrPC, PPC, Constitution, QSO, Contract Act, MFLO.
> If your eval_set uses other names (e.g. Constitution-1973), tell me.
> @PersonA I'm replacing the stubs for /search/suggest, /admin/sources/upload
> and /admin/ingestion with real routes. They switch to Admin-only
> automatically once `app.core.dependencies.require_role` exists. Please add
> tesseract to the backend Dockerfile:

```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
```

---

## Step 1 — Install your tools (≈30 min)

**What & why:** **Git** saves and shares code. **Tesseract** turns pictures of
text (scanned PDFs) into real text. **Docker** runs the team database. Docker
is slow to install, so start it now.

1. **Git** → <https://git-scm.com/download/win>. Download and click **Next** on every screen.
2. **Tesseract** → <https://github.com/UB-Mannheim/tesseract/wiki>. Download
   the 64-bit Windows installer and install it to `C:\Program Files\Tesseract-OCR`.
   Then add it to PATH:
   Windows key → type **environment variables** → **Edit the system environment
   variables** → **Environment Variables…** → under *System variables* select
   **Path** → **Edit** → **New** → paste `C:\Program Files\Tesseract-OCR` → OK, OK, OK.
3. **Docker Desktop** → <https://docs.docker.com/desktop/setup/install/windows-install/>.
   Say **yes** to WSL 2 and restart if asked.
4. Close every terminal. Open a **new PowerShell** and run:
   ```powershell
   git --version
   python --version
   tesseract --version
   ```

**You should see:** `git version 2.x`, `Python 3.10` or higher, `tesseract v5.x`.

**If it breaks:**
- *"is not recognized"* → close the terminal and open a new one. If Tesseract still fails, check the PATH entry for typos.
- Python below 3.10 or the Microsoft Store opens → install Python 3.12 from python.org and **tick "Add python.exe to PATH"** on the first screen.

---

## Step 2 — Get the repo and plug in the code (≈30 min)

**What & why:** You make your own copy of the team code, work on your own
**branch** (a safe side-road, so you never break `main`), and add Person B's files.

### 2.1–2.3 (already done ✅)
You cloned into `Documents\Law-Jawab` and made the branch `feat/ingestion-pipeline`.
Check you're on it: `git branch` should show `* feat/ingestion-pipeline`.

### 2.4 Copy your files into the repo

Unzip this package. Open the unzipped folder `law-jawab-person-b` in one
File Explorer window and `Documents\Law-Jawab` in another. **Copy these
exactly** (none of them exist in the repo yet, so nothing is overwritten):

| From the package | Into the repo folder |
|---|---|
| `backend\app\services\` → `ingestion.py`, `ocr.py`, `parsing.py`, `citations.py`, `trie.py`, `corpus_export.py` | `backend\app\services\` |
| `backend\app\api\` → `suggest.py`, `admin_ingestion.py` | `backend\app\api\` |
| `backend\tests\` → `conftest.py`, `test_ingestion.py`, `test_parsing.py`, `test_citations_and_trie.py`, `test_corpus_export.py` | `backend\tests\` |
| `scripts\` → `_paths.py`, `ingest_folder.py`, `parse_corpus.py`, `load_corpus.py` | `scripts\` |
| `data\sources_template.csv` | `data\` |
| `data\seed\` folder (with `legal_terms.txt`) | `data\` |
| `docs\` → `PERSON_B_GUIDE.md`, `README_PERSON_B.md` | `docs\` |

**Do NOT copy** any `__init__.py` files or `requirements-person-b.txt`. The repo already has its own.

### 2.5 Add your libraries to the team's requirements

Open `backend\requirements.txt` in VS Code and add these 5 lines at the very end, then save (Ctrl+S):
```
pdfplumber>=0.11
python-docx>=1.1
pytesseract>=0.3.10
Pillow>=10.0
reportlab>=4.0
```

### 2.6 Add 3 lines to `.gitignore`

Open `.gitignore` (in the repo root) and add at the end, then save:
```
data/extracted/
data/ingestion_registry.json
data/seed/documents.json
```

### 2.7 Python environment and tests

In PowerShell, inside `Documents\Law-Jawab`:
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
python -m pytest -q
cd ..
```

**You should see:** `(.venv)` at the start of your prompt, then every test passing (your 30 plus the team's).

**If it breaks:**
- *"running scripts is disabled on this system"* → run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer `Y`, then activate again.
- `pip install` fails with *"building wheel"* or *"Microsoft Visual C++"* → Python 3.14 is too new for one library. Paste me the error.
- A test in a teammate's file fails but all of yours pass → not your problem. Tell the team.
- 1 test *skipped* → Tesseract isn't found from Python. Tell me.

### 2.8 Lint check (the team's GitHub runs this on every PR)
```powershell
ruff check backend\app\services backend\app\api backend\tests scripts
```
If it lists problems, run `ruff check --fix backend\app\services backend\app\api backend\tests scripts` and run the check again.

---

## Step 3 — Collect the corpus (the most important step, ≈2 hours)

**What & why:** The data **is** the product. A small set of correct, official
documents beats a big messy pile. You download them by hand from official
sites (no scraping) and write down where each came from, so every answer the
app gives can be traced back to its source.

### 3a. Where to download

| What | Where | How |
|---|---|---|
| Statutes | **Pakistan Code**: <https://pakistancode.gov.pk> | Search the law's name, open it, click the PDF/download icon |
| Supreme Court judgments | <https://www.supremecourt.gov.pk> | Menu → Judgments (search by keyword or year) |
| Lahore High Court | <https://www.lhc.gov.pk> | Judgments / reported judgments section |
| Sindh High Court | <https://caselaw.shc.gov.pk> | Search judgments |

### 3b. What to download (target list)

**Statutes (6):**
1. Constitution of Pakistan, 1973 (needs Articles 8–28, 184, 199)
2. Pakistan Penal Code, 1860
3. Code of Criminal Procedure, 1898 (bail: sections 496–498)
4. Qanun-e-Shahadat Order, 1984
5. Contract Act, 1872
6. Muslim Family Laws Ordinance, 1961 (add the Family Courts Act 1964 and Limitation Act 1908 only if time allows)

**Judgments (10–12):** search these words and pick recent ones that open cleanly:
- *bail 497* / *further inquiry* (4–5 judgments, the main demo topic)
- *quashment of FIR* / *561-A* (2)
- *khula* / *maintenance* (2–3)
- *breach of contract* (2)

### 3c. Digital or scanned? (check every file)

Open the PDF and press **Ctrl+F**, then search for a word you can see on the page.
- **Found** → digital PDF. These are the best choice for the demo.
- **Not found / can't select text** → scanned. It still works (OCR), but keep
  only 1–2 of these, so you can show OCR in the demo.

### 3d. Save the files

Save into the repo's `data\raw\` folder with **short, lowercase names, no
spaces**: `constitution_1973.pdf`, `ppc_1860.pdf`, `crpc_1898.pdf`,
`qso_1984.pdf`, `contract_act_1872.pdf`, `mflo_1961.pdf`, `sc_bail_2022_1.pdf`, …

### 3e. Fill the tracking sheet

Copy `data\sources_template.csv` to `data\sources.csv`, open it in **Excel**,
delete the example rows, and add one row per file:

| column | what to write |
|---|---|
| filename | exactly the file name in `data\raw\` |
| kind | `statute` or `judgment` |
| title | full official name |
| short_name | statutes only. **Use exactly:** `Constitution`, `PPC`, `CrPC`, `QSO`, `Contract Act`, `Limitation Act`, `MFLO`, `Family Courts Act`. These names match the citation detector. |
| court_or_act | e.g. `Supreme Court of Pakistan` or `CrPC` |
| official_url | the page you downloaded it from (copy from the browser bar) |
| retrieved_on | today, e.g. `2026-11-27` |
| notes | anything useful: "scanned", "bail case", … |

Save with **File → Save As → CSV UTF-8 (Comma delimited)**.

**Done when:** every file in `data\raw\` has a row, and every row has an official URL.

---

## Step 4 — Ingest (≈15 min, plus OCR time)

**What & why:** This reads every file: checks it's a real PDF/DOCX/TXT,
fingerprints it with SHA-256 (the same file always gets the same 64-character
code, so duplicates are caught), saves the original untouched, and pulls out
the text page by page, using OCR only where needed.

```powershell
python scripts\ingest_folder.py
```

**You should see** a table, one line per file:
```
FILE                         RESULT     PAGES  OCR  CONF
crpc_1898.pdf                ok           310    0     -
sc_bail_2022_3.pdf           ok            12   12  84.5
```
- `OCR` = how many pages needed OCR, `CONF` = average OCR confidence (0–100).
- **CONF under 60** → open that PDF and decide whether it's good enough. If not, find a digital copy.
- `duplicate` → you downloaded the same file twice. That's fine; it was skipped.

**If it breaks:**
- Very slow → that's OCR on a big scanned file. Wait, or run `python scripts\ingest_folder.py --no-ocr` for now.
- `magic_mismatch` → the "PDF" is actually a web page. Download it again properly.
- Want to start over? Delete `data\extracted\`, `data\ingestion_registry.json` and every file in `data\uploads\` **except** `.gitkeep`, then run again.

---

## Step 5 — Parse and check by eye (≈1.5 hours)

**What & why:** This cuts each law into its sections ("497. When bail may be
taken…") and reads each judgment's court, case number, date, judges and
parties. Then **you** check the result, because the playbook's rule is: never
trust unchecked text.

```powershell
python scripts\parse_corpus.py
```

**You should see** a review report:
```
[statute] CrPC              565 sections | missing numbers (check!): [...]
[judgment] Muhammad Ali v. The State | not found: citation
Wrote 17 items to ...\data\processed\corpus.json for Person C
Wrote 6 laws, 1890 provisions, 11 judgments
```

**Check these by eye.** Open `data\seed\provisions.json` in VS Code and press Ctrl+F:
1. Search `"crpc-497"` and compare its `heading` and `text` with the PDF. They should match.
2. Do the same for `"constitution-10a"`, `"constitution-199"` and `"ppc-302"`.
3. "missing numbers" → sections that really were repealed/omitted are fine. Check 2–3 in the PDF.
4. For judgments, a field marked "not found" is fine. The parser never guesses. Fill in important ones (title, court) by hand in `sources.csv`.

**If a law gives 0 sections or looks wrong (fallback, max 30 min):**
copy the sections you need for the demo from the PDF into a text file, e.g.
`data\raw\crpc_bail_sections.txt`, in this shape:
```
496. In what cases bail to be taken. When any person other than ...
497. When bail may be taken in case of non-bailable offence. (1) When any person ...
498. Power to direct admission to bail or reduction of bail. The amount of every ...
```
Add it to `sources.csv` as a `statute` with `short_name` `CrPC`, remove the bad
PDF's row, then run steps 4 and 5 again.

**Done when:** every law has sections, and the 4 spot-checks match the official text.

---

## Step 6 — Commit and open Pull Request #1 (≈20 min)

**What & why:** A **commit** is a save-point. A **Pull Request (PR)** asks the
team to review and merge your work into `main`. Never push to `main` directly.

```powershell
git status
```
Check the list: you should see your code files, `data/seed/`, `data/processed/corpus.json`
and `data/sources.csv`, and **no PDFs** (`data/raw` is already ignored by the team).

```powershell
git add backend scripts docs data/seed data/processed data/sources.csv data/sources_template.csv .gitignore
git commit -m "feat: add Person B ingestion pipeline, legal parser, corpus export, trie autocomplete and citation detector"
git push -u origin feat/ingestion-pipeline
```

Open the repo on GitHub. A yellow bar says **"Compare & pull request"**: click it.
Title: `feat: Person B data & ingestion lane`. In the description, paste:
```
- [x] Tested locally (30 Person B tests pass, incl. integration with chunker.py)
- [x] No secrets / .env committed
- [x] data/raw and uploads not committed
- [x] Corpus for build_embeddings.py in data/processed/corpus.json
- [x] Docs: docs/README_PERSON_B.md
```
Click **Create pull request** and tell the team lead.

**If it breaks:**
- Push asks for a password → GitHub needs a login popup or a *personal access token*, not your password. Follow the popup.
- `git status` shows PDFs → stop and tell me before committing.
- The PR shows a red ❌ from CI → click it, copy the error and paste it to me.

---

## Step 7 — Hand the corpus to Person C (≈30 min)

**What & why:** Your work feeds the AI. Person C's `scripts/build_embeddings.py`
reads `data/processed/corpus.json` (made in Step 5), cuts it into chunks, turns
them into vectors, and loads them into the database the search uses. Your
database job is done through this file: there are no `laws`/`provisions`
tables yet, so `load_corpus.py` waits until Person A creates them.

Send Person C:
> My PR is up. `data/processed/corpus.json` has N laws and M judgments in your
> format. Please run `python scripts/build_embeddings.py` and tell me the chunk count.

**Optional, if you want to try it yourself** (needs Docker running and Person C's AI libraries installed):
```powershell
docker compose up -d
python scripts\build_embeddings.py
```
You should see `Collected ... legal chunks`. If it complains about a missing
library like `sentence_transformers`, leave this to Person C. It's their lane.

**Later, when Person A adds the tables:** `python scripts\load_corpus.py --dry-run`, then without `--dry-run`. It tells you exactly what's missing if the tables don't match.

---

## Step 8 — Connect the API routes (≈30 min)

**What & why:** `stubs.py` has fake answers for `/api/search/suggest`,
`/api/admin/sources/upload` and `/api/admin/ingestion`. Your routers give real
answers. FastAPI uses the **first** matching route, so you register yours
**before** the stubs and don't need to touch `stubs.py` at all.

Open `backend\app\main.py`. Find this line near the top:
```python
from app.api.stubs import router as api_router
```
Add these two lines **right under it**:
```python
from app.api.admin_ingestion import router as admin_ingestion_router
from app.api.suggest import router as suggest_router
```
Then find the very last line:
```python
app.include_router(api_router, prefix="/api")
```
and add your two routers **above** it, so the end of the file looks like this:
```python
app.include_router(suggest_router, prefix="/api")
app.include_router(admin_ingestion_router, prefix="/api")
app.include_router(api_router, prefix="/api")
```
Save. Your responses keep the stubs' shapes (`"suggestions"` is still a list of strings) and only add extra fields, so Person D's screens keep working.

**Test it:** start the backend the way your team does (usually `docker compose up`),
open <http://localhost:8000/docs> and try:
- `GET /api/search/suggest` with `q=bail` → real suggestions from your data
- `POST /api/admin/sources/upload` with a small PDF → `"job_status": "queued"`
- `GET /api/admin/ingestion` → your job, `status: done`

The server log will show a **SECURITY warning** that admin routes aren't
protected yet. That's expected and honest: login/roles aren't built yet. Your
routes lock themselves to Admin automatically once Person A adds `require_role`.

Commit: `git add backend/app/main.py`, `git commit -m "feat: wire real suggest and admin ingestion routes"`, `git push`.

---

## Step 9 — Hand the Document Analyzer to the team (≈15 min)

Person C's case analysis (document review) and the `/api/documents/upload` route can call your
detector in two lines. Send them this:

```python
from app.services.citations import analyze_text
# library_index maps "CrPC 497" -> provision id, "PLD 2020 SC 1" -> judgment id
result = analyze_text(document_text, library_index)
# result["citations"] has kind, act, number, start/end (for highlighting), linked, library_id
```

Building `library_index` from the seed files:
```python
import json
P = json.load(open("data/seed/provisions.json", encoding="utf-8"))
J = json.load(open("data/seed/judgments.json", encoding="utf-8"))
library_index = {f"{p['law_short_name']} {p['number']}": p["id"] for p in P}
library_index.update({j["citation"]: j["id"] for j in J if j.get("citation")})
```

---

## Step 10 — Finish: README, demo lines, final PR

1. Paste `docs/README_PERSON_B.md` into the team `README.md` (or link to it).
2. `git add`, `git commit -m "docs: Person B README section"`, `git push`. This updates your existing PR.
3. Learn the demo lines and judge answers below.

### What to say in the demo (≈30 seconds)

> "Every document comes from an official Pakistani source, and we log its URL
> and download date. When a file is uploaded we check it three ways (extension,
> type, and its real first bytes), so a renamed virus can't get in. We
> fingerprint it with SHA-256, so the same file can never be added twice. Digital
> pages are read directly, and scanned pages go through Tesseract OCR, with a
> confidence score so low-quality pages get flagged. Our parser splits each law
> into sections and marks everything *unverified* until a teammate checks it.
> And as you type, a Trie gives instant suggestions like Section 497 CrPC."

### Questions judges may ask you

| Question | Simple answer |
|---|---|
| Why SHA-256 for duplicates? | Same file → same 64-character fingerprint every time, and a one-byte change gives a totally different one. Comparing fingerprints is instant, and duplicates are blocked even if the file is renamed. |
| Why check "magic bytes"? | File names can lie. A real PDF always starts with `%PDF-` and a DOCX is a ZIP containing `word/document.xml`. We check the actual content, not just the name. |
| How does OCR fit in? | We try digital text first because it's perfect and fast. Only pages with almost no text go to Tesseract. We save its confidence per page and flag anything under 60 for a human check. |
| How do you find sections in a 300-page law? | A regex finds lines that look like "497. Heading". PDFs repeat every number in the table of contents, so we keep the *longest increasing sequence* of section numbers. That's a classic algorithm that drops the contents page and false matches automatically. |
| What is a Trie and why use it? | A tree where each step is one letter. To autocomplete "sec 49" we walk 6 steps, no matter how many thousands of items we have. A heap then picks the top suggestions, with verified ones first. |
| What if the parser is wrong? | Everything is saved as *unverified* and shown that way in the UI until a teammate checks it against the official source. For the demo we spot-checked the key sections by hand. |
| Did you scrape the websites? | No. We downloaded by hand from official portals and logged each source, which respects their terms. Automated crawling is Phase 2. |
| Is uploaded text safe for the AI? | We treat it purely as data. We store it and search it, but never execute it or follow instructions written inside it. |
| What would you build next? | Crawlers with change monitoring, Urdu OCR, treatment flags (followed / overruled) for all cases, and amendment tracking. |

---

## Rules to remember all night
- **Stuck more than 30 minutes?** Message the team and take the fallback in that step.
- **Commit every time something works.**
- **Never commit** `.env`, `data/raw/`, `data/uploads/`.
- **Never present unverified text as settled law.**
