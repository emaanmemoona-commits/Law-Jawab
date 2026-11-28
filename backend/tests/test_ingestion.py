"""Tests for file validation, SHA-256 duplicates, extraction and OCR."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services.ingestion import (
    IngestionError,
    IngestionRegistry,
    extract_pages,
    ingest_bytes,
    sha256_of,
    validate_file,
)
from app.services.ocr import tesseract_available

SAMPLE_TEXT = (
    "497. When bail may be taken in case of non-bailable offence. "
    "When any person accused of any non-bailable offence is arrested he may be released on bail."
)


def make_digital_pdf(text: str = SAMPLE_TEXT) -> bytes:
    """A real PDF with selectable text (like Pakistan Code downloads)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for chunk in [text[i:i + 80] for i in range(0, len(text), 80)]:
        pdf.drawString(50, y, chunk)
        y -= 16
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def make_scanned_pdf() -> bytes:
    """A PDF that is only a picture of text (like a scanned judgment)."""
    img = Image.new("RGB", (1700, 600), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for name in ("arial.ttf", "DejaVuSans.ttf"):  # Windows has Arial, Linux has DejaVu
        try:
            font = ImageFont.truetype(name, 48)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default(size=48)
    draw.text((60, 80), "IN THE SUPREME COURT OF PAKISTAN", fill="black", font=font)
    draw.text((60, 200), "Criminal Petition No. 12 of 2022", fill="black", font=font)
    draw.text((60, 320), "Bail is the rule and refusal an exception", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=200)
    return buf.getvalue()


@pytest.fixture
def dirs(tmp_path):
    return {
        "registry": IngestionRegistry(tmp_path / "registry.json"),
        "upload_dir": tmp_path / "uploads",
        "extracted_dir": tmp_path / "extracted",
    }


# ---------- validation ----------

def test_rejects_wrong_extension():
    with pytest.raises(IngestionError) as err:
        validate_file("virus.exe", b"MZ....")
    assert err.value.code == "bad_extension"


def test_rejects_fake_pdf():
    """A text file renamed to .pdf must be caught by the magic-bytes check."""
    with pytest.raises(IngestionError) as err:
        validate_file("fake.pdf", b"hello I am not a pdf")
    assert err.value.code == "magic_mismatch"


def test_rejects_mime_lie():
    with pytest.raises(IngestionError) as err:
        validate_file("a.pdf", make_digital_pdf(), declared_mime="image/png")
    assert err.value.code == "mime_mismatch"


def test_rejects_empty_file():
    with pytest.raises(IngestionError) as err:
        validate_file("a.txt", b"")
    assert err.value.code == "empty_file"


def test_accepts_real_pdf_and_txt():
    assert validate_file("law.pdf", make_digital_pdf())[0] == ".pdf"
    assert validate_file("note.txt", b"Section 497 CrPC")[0] == ".txt"


# ---------- SHA-256 duplicates ----------

def test_same_bytes_same_hash_different_bytes_different_hash():
    assert sha256_of(b"abc") == sha256_of(b"abc")
    assert sha256_of(b"abc") != sha256_of(b"abd")
    assert len(sha256_of(b"abc")) == 64


def test_duplicate_upload_is_blocked(dirs):
    data = make_digital_pdf()
    ingest_bytes("crpc.pdf", data, **dirs, use_ocr=False)
    with pytest.raises(IngestionError) as err:
        ingest_bytes("crpc_copy.pdf", data, **dirs, use_ocr=False)
    assert err.value.code == "duplicate"
    statuses = sorted(j["status"] for j in dirs["registry"].list_jobs())
    assert statuses == ["done", "duplicate"]


def test_user_filename_never_used_on_disk(dirs):
    result = ingest_bytes("../../evil.txt", b"Section 302 PPC", **dirs, use_ocr=False)
    assert result.original_filename == "evil.txt"
    assert ".." not in result.stored_filename
    assert (dirs["upload_dir"] / result.stored_filename).exists()


def test_failed_job_is_recorded(dirs):
    with pytest.raises(IngestionError):
        ingest_bytes("bad.pdf", b"not a pdf", **dirs)
    job = dirs["registry"].list_jobs()[0]
    assert job["status"] == "failed" and "magic_mismatch" in job["error"]


# ---------- extraction ----------

def test_digital_pdf_extracts_text_without_ocr():
    pages = extract_pages(make_digital_pdf(), ".pdf", use_ocr=False)
    assert len(pages) == 1
    assert pages[0].method == "digital"
    assert "non-bailable" in pages[0].text


@pytest.mark.skipif(not tesseract_available(), reason="Tesseract not installed")
def test_scanned_pdf_uses_ocr_with_confidence():
    pages = extract_pages(make_scanned_pdf(), ".pdf", use_ocr=True)
    assert pages[0].method == "ocr"
    assert "SUPREME COURT" in pages[0].text.upper()
    assert pages[0].ocr_confidence is not None and pages[0].ocr_confidence > 50


def test_docx_extraction():
    import docx

    document = docx.Document()
    document.add_paragraph("Section 9 of the Muslim Family Laws Ordinance")
    buf = io.BytesIO()
    document.save(buf)
    pages = extract_pages(buf.getvalue(), ".docx")
    assert "Muslim Family Laws" in pages[0].text
