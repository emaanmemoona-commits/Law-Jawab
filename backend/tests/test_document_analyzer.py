"""Tests for the Document Analyzer service (upload -> citations -> library links)."""

import json

import pytest

from app.services.document_analyzer import analyze_upload, get_analysis, library_index
from app.services.ingestion import IngestionError

CASE_FILE = (
    "FIR No. 42/2026 was registered u/s 302 PPC. The accused seeks post-arrest bail "
    "under Section 497 Cr.P.C. and relies on PLD 2020 SC 1 and Article 10-A."
)


@pytest.fixture
def dirs(tmp_path):
    seed = tmp_path / "seed"
    seed.mkdir()
    (seed / "provisions.json").write_text(json.dumps([
        {"id": "crpc-497", "law_short_name": "CrPC", "number": "497"},
        {"id": "ppc-302", "law_short_name": "PPC", "number": "302"},
    ]), encoding="utf-8")
    (seed / "judgments.json").write_text(json.dumps([
        {"id": "j1", "citation": "PLD 2020 SC 1", "title": "A v. The State"},
    ]), encoding="utf-8")
    return {"seed_dir": seed, "upload_dir": tmp_path / "up", "results_dir": tmp_path / "res"}


def test_library_index(dirs):
    index = library_index(dirs["seed_dir"])
    assert index == {"CrPC 497": "crpc-497", "PPC 302": "ppc-302", "PLD 2020 SC 1": "j1"}


def test_upload_finds_and_links_citations(dirs):
    result = analyze_upload("fir.txt", CASE_FILE.encode(), **dirs, use_ocr=False)
    assert result["status"] == "completed"
    assert result["extracted_citations"] == ["Constitution 10A", "CrPC 497", "PLD 2020 SC 1", "PPC 302"]
    assert result["linked_count"] == 3  # Article 10-A is not in this small test library
    assert result["unlinked_count"] == 1
    assert get_analysis(result["document_id"], dirs["results_dir"])["linked_count"] == 3


def test_same_file_twice_reuses_result(dirs):
    first = analyze_upload("a.txt", CASE_FILE.encode(), **dirs, use_ocr=False)
    second = analyze_upload("b.txt", CASE_FILE.encode(), **dirs, use_ocr=False)
    assert first["document_id"] == second["document_id"]
    assert second["filename"] == "b.txt"
    assert len(list(dirs["upload_dir"].iterdir())) == 1  # stored once


def test_bad_file_rejected(dirs):
    with pytest.raises(IngestionError):
        analyze_upload("evil.exe", b"MZ...", **dirs)


def test_get_analysis_blocks_path_tricks(dirs):
    assert get_analysis("../../etc/passwd", dirs["results_dir"]) is None
    assert get_analysis("0123456789abcdef", dirs["results_dir"]) is None
