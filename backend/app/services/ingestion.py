"""
Ingestion service for Law-Jawab (Person B lane).

"Ingestion" = taking a file someone gives us and turning it into clean,
trustworthy, page-by-page text we can store and search.

The pipeline (each step is one function below):

    file bytes
      -> validate_file()      is it really a PDF/DOCX/TXT, and not too big?
      -> sha256_of()          fingerprint, so the same file is never stored twice
      -> save_original()      keep the untouched original with a random name
      -> extract_pages()      digital text first, OCR only for pages that need it
      -> IngestionResult      page text + OCR confidence, ready for the database

Security rule: text inside an uploaded file is UNTRUSTED DATA. We only
read and store it. We never execute it or treat it as instructions.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import threading
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.services.ocr import ocr_image, tesseract_available

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Settings (can be changed with environment variables, never hard-code secrets)
# ---------------------------------------------------------------------------

MAX_FILE_BYTES = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024


def _default_data_dir() -> Path:
    """
    Find the repo's data/ folder no matter which folder the server or a
    script was started from (repo root, backend/, or inside Docker).
    Order: DATA_DIR env var -> <repo>/data next to this code -> ./data
    """
    env = os.getenv("DATA_DIR")
    if env:
        return Path(env)
    repo_data = Path(__file__).resolve().parents[3] / "data"
    if repo_data.is_dir():
        return repo_data
    return Path("data")


DATA_DIR = _default_data_dir()
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DATA_DIR / "uploads")))
# Per-file extraction results. NOTE: data/processed/ belongs to the corpus
# file that Person C's build_embeddings.py reads, so we use data/extracted/.
EXTRACTED_DIR = Path(os.getenv("EXTRACTED_DIR", str(DATA_DIR / "extracted")))
REGISTRY_PATH = Path(os.getenv("INGESTION_REGISTRY", str(DATA_DIR / "ingestion_registry.json")))

# A page with fewer real characters than this is treated as "scanned"
# and sent to OCR.
MIN_TEXT_CHARS_PER_PAGE = 40
OCR_DPI = 300  # 300 dots-per-inch is the sweet spot for Tesseract

ALLOWED_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


# ---------------------------------------------------------------------------
# Data shapes
# ---------------------------------------------------------------------------


class IngestionError(Exception):
    """A file was rejected. `code` is short and machine-friendly for the API."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PageText:
    """Text of one page, and how we got it."""

    page_number: int  # starts at 1, like a real book
    text: str
    method: str  # "digital" | "ocr" | "empty"
    ocr_confidence: float | None = None  # only set when method == "ocr"


@dataclass
class IngestionResult:
    """Everything we learned about one file."""

    original_filename: str
    stored_filename: str
    sha256: str
    mime_type: str
    size_bytes: int
    pages: list[PageText] = field(default_factory=list)
    ingested_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def ocr_pages(self) -> int:
        return sum(1 for p in self.pages if p.method == "ocr")

    @property
    def avg_ocr_confidence(self) -> float | None:
        scores = [p.ocr_confidence for p in self.pages if p.ocr_confidence is not None]
        return round(sum(scores) / len(scores), 1) if scores else None

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text)

    def to_dict(self) -> dict:
        data = asdict(self)
        data.update(
            page_count=self.page_count,
            ocr_pages=self.ocr_pages,
            avg_ocr_confidence=self.avg_ocr_confidence,
        )
        return data


# ---------------------------------------------------------------------------
# Step 1: validation
# ---------------------------------------------------------------------------


def _looks_like_pdf(data: bytes) -> bool:
    # Every real PDF starts with the "magic bytes" %PDF-
    return data[:5] == b"%PDF-"


def _looks_like_docx(data: bytes) -> bool:
    # A .docx is secretly a ZIP file that contains word/document.xml
    if data[:4] != b"PK\x03\x04":
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return "word/document.xml" in zf.namelist()
    except zipfile.BadZipFile:
        return False


def _looks_like_text(data: bytes) -> bool:
    # Plain text has no NUL bytes and decodes as UTF-8 (or Windows-1252).
    if b"\x00" in data[:8192]:
        return False
    for encoding in ("utf-8", "cp1252"):
        try:
            data[:8192].decode(encoding)
            return True
        except UnicodeDecodeError:
            continue
    return False


_MAGIC_CHECKS: dict[str, Callable[[bytes], bool]] = {
    ".pdf": _looks_like_pdf,
    ".docx": _looks_like_docx,
    ".txt": _looks_like_text,
}


def validate_file(
    filename: str, data: bytes, declared_mime: str | None = None
) -> tuple[str, str]:
    """
    Check a file BEFORE we trust it. Three locks on the door:
      1. extension is on the allow-list (.pdf, .docx, .txt)
      2. the declared MIME type (what the browser says) matches, if given
      3. the magic bytes (the real first bytes of the file) match

    Returns (extension, mime_type). Raises IngestionError if anything is wrong.
    """
    if not data:
        raise IngestionError("empty_file", "The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise IngestionError(
            "too_large",
            f"File is {len(data) / 1_048_576:.1f} MB; the limit is "
            f"{MAX_FILE_BYTES / 1_048_576:.0f} MB.",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise IngestionError(
            "bad_extension", f"'{ext or 'no extension'}' is not allowed. Use PDF, DOCX or TXT."
        )

    expected_mime = ALLOWED_TYPES[ext]
    # Browsers sometimes send generic types; accept those, reject clear lies.
    generic = {None, "", "application/octet-stream"}
    if declared_mime not in generic and declared_mime.split(";")[0].strip() != expected_mime:
        raise IngestionError(
            "mime_mismatch",
            f"File says it is '{declared_mime}' but a {ext} must be '{expected_mime}'.",
        )

    if not _MAGIC_CHECKS[ext](data):
        raise IngestionError(
            "magic_mismatch",
            f"The file's contents do not look like a real {ext} file.",
        )

    return ext, expected_mime


# ---------------------------------------------------------------------------
# Step 2: fingerprint (SHA-256) and duplicate registry
# ---------------------------------------------------------------------------


def sha256_of(data: bytes) -> str:
    """
    SHA-256 turns any file into a 64-character fingerprint.
    Same file -> same fingerprint, always. Change one byte -> totally
    different fingerprint. That is how we catch duplicate uploads.
    """
    return hashlib.sha256(data).hexdigest()


class IngestionRegistry:
    """
    A tiny JSON "notebook" of every ingestion job.

    It powers two things:
      * duplicate detection (have we seen this SHA-256 before?)
      * the Admin Ingestion Monitor (status, failures, OCR confidence)

    It works with no database, so Person B is never blocked. When the
    database is ready, the same information is also written to the
    `documents` table by scripts/load_corpus.py.
    """

    def __init__(self, path: Path = REGISTRY_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> dict:
        if not self.path.exists():
            return {"jobs": {}}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logger.error("Registry file %s is corrupted; starting fresh copy", self.path)
            return {"jobs": {}}

    def _write(self, data: dict) -> None:
        # Write to a temp file then swap, so a crash never leaves half a file.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def find_done(self, sha256: str) -> dict | None:
        """Return the finished job with this fingerprint, if any."""
        with self._lock:
            for job in self._read()["jobs"].values():
                if job.get("sha256") == sha256 and job.get("status") == "done":
                    return job
        return None

    def upsert(self, job_id: str, **fields) -> dict:
        """Create or update one job record."""
        with self._lock:
            data = self._read()
            job = data["jobs"].get(job_id, {"job_id": job_id})
            job.update(fields)
            job["updated_at"] = datetime.now(UTC).isoformat()
            data["jobs"][job_id] = job
            self._write(data)
            return job

    def list_jobs(self) -> list[dict]:
        """All jobs, newest first."""
        with self._lock:
            jobs = list(self._read()["jobs"].values())
        return sorted(jobs, key=lambda j: j.get("updated_at", ""), reverse=True)


# ---------------------------------------------------------------------------
# Step 3: save the untouched original
# ---------------------------------------------------------------------------


def save_original(data: bytes, ext: str, upload_dir: Path = UPLOAD_DIR) -> str:
    """
    Store the exact original bytes under a RANDOM name (e.g. 3f9c...e1.pdf).

    Why random? A user could name a file "../../evil.py". We never use
    their name on disk, so they cannot choose where the file lands.
    Returns the stored file name.
    """
    upload_dir = Path(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    # "xb" = create new file, fail if it somehow already exists.
    with open(upload_dir / stored_name, "xb") as fh:
        fh.write(data)
    return stored_name


# ---------------------------------------------------------------------------
# Step 4: extract text (digital first, OCR fallback per page)
# ---------------------------------------------------------------------------


def _clean(text: str) -> str:
    """Remove invisible junk characters and trailing spaces."""
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def _extract_pdf(data: bytes, use_ocr: bool) -> list[PageText]:
    import pdfplumber

    pages: list[PageText] = []
    ocr_ready = use_ocr and tesseract_available()
    if use_ocr and not ocr_ready:
        logger.warning("Tesseract not found: scanned pages will be marked 'empty'.")

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for index, page in enumerate(pdf.pages, start=1):
            digital = _clean(page.extract_text() or "")
            real_chars = sum(ch.isalnum() for ch in digital)

            if real_chars >= MIN_TEXT_CHARS_PER_PAGE:
                pages.append(PageText(index, digital, "digital"))
                continue

            if ocr_ready:
                try:
                    image = page.to_image(resolution=OCR_DPI).original
                    result = ocr_image(image)
                    pages.append(
                        PageText(index, _clean(result.text), "ocr", result.confidence)
                    )
                    continue
                except Exception:  # one bad page must not kill the file
                    logger.exception("OCR failed on page %d", index)

            pages.append(PageText(index, digital, "digital" if digital else "empty"))
    return pages


def _extract_docx(data: bytes) -> list[PageText]:
    import docx  # python-docx

    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:  # tables are not in .paragraphs
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    # DOCX files have no fixed pages, so we store everything as page 1.
    return [PageText(1, _clean("\n".join(parts)), "digital")]


def _extract_txt(data: bytes) -> list[PageText]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return [PageText(1, _clean(text), "digital")]


def extract_pages(data: bytes, ext: str, use_ocr: bool = True) -> list[PageText]:
    """Pick the right reader for the file type."""
    if ext == ".pdf":
        return _extract_pdf(data, use_ocr)
    if ext == ".docx":
        return _extract_docx(data)
    if ext == ".txt":
        return _extract_txt(data)
    raise IngestionError("bad_extension", f"No reader for {ext}")


# ---------------------------------------------------------------------------
# The whole pipeline in one call
# ---------------------------------------------------------------------------


def ingest_bytes(
    filename: str,
    data: bytes,
    declared_mime: str | None = None,
    registry: IngestionRegistry | None = None,
    upload_dir: Path = UPLOAD_DIR,
    extracted_dir: Path = EXTRACTED_DIR,
    use_ocr: bool = True,
    job_id: str | None = None,
) -> IngestionResult:
    """
    Run the full pipeline on one file and record the job in the registry.

    Raises IngestionError("duplicate", ...) if the exact same file was
    already ingested. Every outcome (done / failed / duplicate) is logged
    in the registry so the Admin Ingestion Monitor can show it.
    """
    registry = registry or IngestionRegistry()
    job_id = job_id or uuid.uuid4().hex
    safe_name = Path(filename).name  # strip any folder parts from the user's name
    registry.upsert(job_id, original_filename=safe_name, status="processing")

    try:
        ext, mime = validate_file(safe_name, data, declared_mime)
        digest = sha256_of(data)

        existing = registry.find_done(digest)
        if existing:
            registry.upsert(
                job_id, status="duplicate", sha256=digest,
                duplicate_of=existing["job_id"],
                error=f"Same file as '{existing.get('original_filename')}'",
            )
            raise IngestionError(
                "duplicate",
                f"This exact file was already ingested as "
                f"'{existing.get('original_filename')}'.",
            )

        stored = save_original(data, ext, upload_dir)
        pages = extract_pages(data, ext, use_ocr=use_ocr)
        result = IngestionResult(
            original_filename=safe_name, stored_filename=stored, sha256=digest,
            mime_type=mime, size_bytes=len(data), pages=pages,
        )

        extracted_dir = Path(extracted_dir)
        extracted_dir.mkdir(parents=True, exist_ok=True)
        (extracted_dir / f"{digest}.json").write_text(
            json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )

        low_conf = [
            p.page_number for p in pages
            if p.ocr_confidence is not None and p.ocr_confidence < 60
        ]
        registry.upsert(
            job_id, status="done", sha256=digest, stored_filename=stored,
            mime_type=mime, size_bytes=len(data), page_count=result.page_count,
            ocr_pages=result.ocr_pages, avg_ocr_confidence=result.avg_ocr_confidence,
            low_confidence_pages=low_conf,
            empty_pages=[p.page_number for p in pages if p.method == "empty"],
            error=None,
        )
        logger.info(
            "Ingested %s: %d pages (%d OCR)", safe_name, result.page_count, result.ocr_pages
        )
        return result

    except IngestionError as exc:
        if exc.code != "duplicate":
            registry.upsert(job_id, status="failed", error=f"{exc.code}: {exc.message}")
        raise
    except Exception as exc:
        logger.exception("Unexpected failure ingesting %s", safe_name)
        registry.upsert(job_id, status="failed", error=f"internal_error: {exc}")
        raise IngestionError("internal_error", "Could not process this file.") from exc


def ingest_path(path: Path, **kwargs) -> IngestionResult:
    """Convenience wrapper: ingest a file that is already on disk."""
    path = Path(path)
    return ingest_bytes(path.name, path.read_bytes(), **kwargs)
