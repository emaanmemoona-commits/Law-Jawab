"""
Tests for the Person B -> Person C hand-off (data/processed/corpus.json).

The integration tests run Person C's real chunker on our output, so if the
two parts ever stop fitting together, these tests fail.
"""

import pytest

from app.services.corpus_export import build_corpus, statute_text_for_chunker
from app.services.parsing import parse_statute

CRPC_TEXT = """496. In what cases bail to be taken. When any person other than a person accused
of a non-bailable offence is arrested, such person shall be released on bail.
497. When bail may be taken in case of non-bailable offence. (1) When any person
accused of any non-bailable offence is arrested he may be released on bail.
Section 496 shall not apply to such a person.
498. Power to direct admission to bail or reduction of bail. The amount of every
bond shall be fixed with due regard to the circumstances of the case.
"""


def sample_corpus():
    provisions = []
    for p in parse_statute(CRPC_TEXT, "CrPC"):
        item = p.to_dict()
        item["law_id"] = "crpc"
        provisions.append(item)
    laws = [{"id": "crpc", "title": "Code of Criminal Procedure, 1898", "short_name": "CrPC",
             "status": "unverified", "official_url": "https://pakistancode.gov.pk/x"}]
    judgments = [
        {"title": "Muhammad Ali v. The State", "citation": None,
         "case_number": "Criminal Petition No. 12 of 2022", "court": "Supreme Court of Pakistan",
         "full_text": "HELD:\nBail is a rule and refusal an exception.", "official_url": "https://scp/x"},
        {"title": "No text judgment", "full_text": ""},  # skipped: nothing to search
    ]
    return build_corpus(laws, provisions, judgments)


def test_corpus_shape_matches_build_embeddings():
    corpus = sample_corpus()
    statutes = [c for c in corpus if c["source_type"] == "statute"]
    judgment = next(c for c in corpus if c["source_type"] == "judgment")
    assert len(statutes) == 3 and len(corpus) == 4  # one item per section + 1 judgment
    for key in ("source_type", "short_title", "title", "text", "status", "source_url"):
        assert key in statutes[0]
    for key in ("source_type", "citation", "title", "court", "text", "status", "source_url"):
        assert key in judgment
    assert statutes[0]["text"].startswith("Section 496. In what cases bail to be taken.")
    assert judgment["citation"] == "Criminal Petition No. 12 of 2022"  # fallback when unreported


def test_each_section_keeps_its_own_status():
    provisions = []
    for p in parse_statute(CRPC_TEXT, "CrPC"):
        item = p.to_dict()
        item["law_id"] = "crpc"
        item["id"] = f"crpc-{p.number}"
        provisions.append(item)
    provisions[1]["status"] = "verified"  # a teammate checked Section 497
    law = {"id": "crpc", "title": "CrPC", "short_name": "CrPC", "status": "unverified"}
    corpus = build_corpus([law], provisions, [])
    assert [c["status"] for c in corpus] == ["unverified", "verified", "unverified"]
    assert corpus[1]["provision_id"] == "crpc-497"


def test_constitution_uses_article_word():
    text = statute_text_for_chunker("Constitution", [{"number": "10A", "heading": "Right to fair trial", "text": "x", "order": 1}])
    assert text.startswith("Article 10A. Right to fair trial.")


def test_works_with_person_c_chunker():
    chunker = pytest.importorskip("app.services.chunker")  # exists in the team repo
    ids, texts = [], []
    for item in [c for c in sample_corpus() if c["source_type"] == "statute"]:
        for c in chunker.chunk_statute(short_title=item["short_title"], full_title=item["title"],
                                       raw_text=item["text"], status=item["status"],
                                       source_url=item["source_url"]):
            ids.append(c.chunk_id)
            texts.append(c.text)
    # exactly one chunk per section, and the "Section 496 shall not apply"
    # line inside 497 must NOT create a fake extra chunk
    assert ids == ["CrPC-496", "CrPC-497", "CrPC-498"]
    assert "Section 496 shall not apply" in texts[1]


def test_judgment_works_with_person_c_chunker():
    chunker = pytest.importorskip("app.services.chunker")
    item = next(c for c in sample_corpus() if c["source_type"] == "judgment")
    chunks = chunker.chunk_judgment(citation=item["citation"], case_title=item["title"],
                                    court=item["court"], raw_text=item["text"],
                                    status=item["status"], source_url=item["source_url"])
    assert chunks and chunks[0].chunk_id.startswith("Criminal-Petition-No-12-of-2022-para-")
