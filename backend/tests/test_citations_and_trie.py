"""Tests for the citation detector and the Trie autocomplete."""

from app.services.citations import analyze_text, detect_citations
from app.services.trie import build_trie


def keys(text):
    return [c.key for c in detect_citations(text)]


def test_statute_citations_in_many_writing_styles():
    assert keys("He applied under Section 497 Cr.P.C. for bail.") == ["CrPC 497"]
    assert keys("FIR registered u/s 302 PPC") == ["PPC 302"]
    assert keys("Article 10-A of the Constitution") == ["Constitution 10A"]
    assert keys("Article 199") == ["Constitution 199"]  # Article alone = Constitution
    assert keys("sections 496 to 498 CrPC") == ["CrPC 496", "CrPC 497", "CrPC 498"]
    assert keys("Section 9 of the Muslim Family Laws Ordinance, 1961") == ["MFLO 9"]


def test_case_citations():
    assert keys("relied on PLD 2020 SC 1 and 2021 SCMR 1234") == ["PLD 2020 SC 1", "2021 SCMR 1234"]


def test_no_false_positive_from_ordinary_words():
    assert keys("There were two cases. 302 people attended.") == []


def test_linking_to_library():
    result = analyze_text(
        "Bail under Section 497 CrPC, see PLD 2020 SC 1 and 2001 YLR 9.",
        {"CrPC 497": "prov-497", "PLD 2020 SC 1": "judg-1"},
    )
    assert result["linked_count"] == 2
    assert result["unlinked_count"] == 1  # 2001 YLR 9 is not in our library: no fake link


def sample_trie():
    return build_trie(
        provisions=[
            {"id": "p1", "law_short_name": "CrPC", "number": "497",
             "heading": "When bail may be taken in case of non-bailable offence", "status": "verified"},
            {"id": "p2", "law_short_name": "CrPC", "number": "498",
             "heading": "Power to direct admission to bail"},
            {"id": "p3", "law_short_name": "PPC", "number": "302", "heading": "Punishment of qatl-i-amd"},
            {"id": "p4", "law_short_name": "Constitution", "number": "199", "heading": "Jurisdiction of High Court"},
        ],
        judgments=[{"id": "j1", "citation": "PLD 2020 SC 1", "title": "Muhammad Ali v. The State"}],
        terms=["bail", "pre-arrest bail", "# comment lines are ignored"],
    )


def test_trie_prefix_search():
    trie = sample_trie()
    labels = [s.label for s in trie.search("sec 49")]
    assert labels[0].startswith("Section 497 CrPC")  # verified ranks first
    assert any(label.startswith("Section 498 CrPC") for label in labels)


def test_trie_natural_typing():
    trie = sample_trie()
    assert trie.search("crpc 497")[0].ref_id == "p1"
    assert trie.search("Cr.P.C. 497")[0].ref_id == "p1"
    assert trie.search("article 19")[0].ref_id == "p4"
    assert trie.search("muhammad ali")[0].ref_id == "j1"
    assert trie.search("pld 2020")[0].ref_id == "j1"


def test_trie_terms_limits_and_empty():
    trie = sample_trie()
    assert "pre-arrest bail" in [s.label for s in trie.search("pre")]
    assert trie.search("zzz") == []
    assert trie.search("") == []
    assert len(trie.search("b", limit=2)) == 2  # limit is respected
    bail = [s.ref_id for s in trie.search("bail")]
    assert "p1" in bail and "p2" in bail  # found via words in the headings
    assert all(not s.label.startswith("#") for s in trie.search("#"))


def test_whole_word_beats_longer_word():
    trie = build_trie(provisions=[
        {"id": "c170", "law_short_name": "Contract Act", "number": "170", "heading": "Bailee's particular lien"},
        {"id": "c148", "law_short_name": "Contract Act", "number": "148", "heading": "Bailment, bailor and bailee defined"},
        {"id": "p497", "law_short_name": "CrPC", "number": "497",
         "heading": "When bail may be taken in case of non-bailable offence"},
    ])
    assert trie.search("bail")[0].ref_id == "p497"  # "bail" itself, not "bailee"
