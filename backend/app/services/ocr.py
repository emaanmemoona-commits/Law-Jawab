"""
OCR helper for Law-Jawab (Person B lane).

What is OCR? A scanned PDF is just a photo of paper. A computer cannot
"read" a photo, so we use Tesseract (a free OCR program) to look at the
picture and turn the shapes of letters back into real text.

This module has ONE job: take a page image and give back
(text, confidence), where confidence is 0-100 (how sure Tesseract is).
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass

from PIL import Image

logger = logging.getLogger(__name__)

# Common Windows install location for Tesseract (UB Mannheim installer).
_WINDOWS_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


@dataclass(frozen=True)
class OcrResult:
    """The output of reading one page image."""

    text: str
    confidence: float  # average word confidence, 0-100 (0 if nothing read)


def _configure_tesseract() -> bool:
    """
    Tell pytesseract where tesseract.exe is.

    Order: TESSERACT_CMD env var -> program on PATH -> Windows default folder.
    Returns True if Tesseract was found.
    """
    import pytesseract

    custom = os.getenv("TESSERACT_CMD")
    if custom and os.path.exists(custom):
        pytesseract.pytesseract.tesseract_cmd = custom
        return True
    if shutil.which("tesseract"):
        return True
    if os.path.exists(_WINDOWS_DEFAULT):
        pytesseract.pytesseract.tesseract_cmd = _WINDOWS_DEFAULT
        return True
    return False


def tesseract_available() -> bool:
    """True if Tesseract is installed and can be called."""
    try:
        import pytesseract

        if not _configure_tesseract():
            return False
        pytesseract.get_tesseract_version()
        return True
    except (ImportError, OSError, RuntimeError):  # any failure means "not usable"
        return False


def ocr_image(image: Image.Image, lang: str = "eng") -> OcrResult:
    """
    Read text from one page image.

    We ask Tesseract for word-level data so we can compute an honest
    confidence score (the average confidence of every real word).
    """
    import pytesseract

    if not _configure_tesseract():
        raise RuntimeError(
            "Tesseract is not installed or not on PATH. "
            "Install it, or set the TESSERACT_CMD environment variable."
        )

    # Grayscale images give Tesseract cleaner results.
    gray = image.convert("L")

    data = pytesseract.image_to_data(
        gray, lang=lang, output_type=pytesseract.Output.DICT
    )

    confidences: list[float] = []
    for word, conf in zip(data.get("text", []), data.get("conf", [])):
        try:
            conf_value = float(conf)
        except (TypeError, ValueError):
            continue
        # Tesseract uses -1 for "this box is not a word".
        if word.strip() and conf_value >= 0:
            confidences.append(conf_value)

    # image_to_string keeps line breaks better than joining the words.
    text = pytesseract.image_to_string(gray, lang=lang)
    avg_conf = round(sum(confidences) / len(confidences), 1) if confidences else 0.0

    logger.debug("OCR read %d words, avg confidence %.1f", len(confidences), avg_conf)
    return OcrResult(text=text.strip(), confidence=avg_conf)
