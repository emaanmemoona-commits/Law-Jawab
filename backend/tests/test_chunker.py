from app.services.chunker import chunk_judgment, chunk_statute
from app.services.fts import search_fts_memory


def test_chunk_statute_preserves_section_boundaries():
    raw_statute = """
Section 378. Theft.
Whoever, intending to take dishonestly any movable property out of the possession of any person without that person's consent, moves that property in order to such taking, is said to commit theft.

Section 379. Punishment for theft.
Whoever commits theft shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both.
"""
    chunks = chunk_statute(
        short_title="PPC",
        full_title="Pakistan Penal Code, 1860",
        raw_text=raw_statute,
        status="verified",
        source_url="https://pakistancode.gov.pk",
    )
    assert len(chunks) == 2
    assert chunks[0].chunk_id == "PPC-378"
    assert chunks[1].chunk_id == "PPC-379"
    assert chunks[0].status == "verified"
    assert "movable property" in chunks[0].text


def test_chunk_judgment_splits_with_overlap_and_citation():
    long_reasoning = " ".join(["The petitioner seeks post-arrest bail under Section 497 CrPC."] * 140)
    raw_judgment = f"""
FACTS:
The accused was arrested without warrant in an FIR registered under Section 379 PPC.

REASONING:
{long_reasoning}
"""
    chunks = chunk_judgment(
        citation="2023 SCMR 412",
        case_title="Muhammad Ali v. The State",
        court="Supreme Court of Pakistan",
        raw_text=raw_judgment,
        status="verified",
        target_tokens=300,
        overlap_tokens=60,
    )
    assert len(chunks) >= 2
    assert all(c.chunk_id.startswith("2023-SCMR-412-para-") for c in chunks)
    assert all(c.jurisdiction == "Pakistan" for c in chunks)


def test_search_fts_memory_ranks_exact_section_match_first():
    statute_text = """
Section 378. Theft.
Dishonest taking of movable property without consent.

Section 497. When bail may be taken in case of non-bailable offence.
Release on bail for non-bailable offence arrested without warrant.
"""
    chunks = chunk_statute(
        short_title="CrPC",
        full_title="Code of Criminal Procedure, 1898",
        raw_text=statute_text,
        status="verified",
    )
    hits = search_fts_memory(chunks, "Section 497 bail non-bailable", verified_only=True)
    assert len(hits) >= 1
    assert hits[0].chunk_id == "CrPC-497"
