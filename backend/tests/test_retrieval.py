from app.services.chunker import chunk_statute
from app.services.retrieval import (
    embed_texts,
    hybrid_search_memory,
    reciprocal_rank_fusion,
)


def test_hybrid_search_returns_ranked_citation_refs_and_filters_superseded():
    raw_statute = """
Section 378. Theft.
Whoever, intending to take dishonestly any movable property out of the possession of any person without consent, commits theft.

Section 497. When bail may be taken in case of non-bailable offence.
When any person accused of any non-bailable offence is arrested or detained without warrant, he may be released on bail.
"""
    chunks = chunk_statute(
        short_title="LawPack",
        full_title="Criminal Procedure & Penal Provisions",
        raw_text=raw_statute,
        status="verified",
        source_url="https://pakistancode.gov.pk",
    )
    chunks[0].status = "superseded"

    embeddings = embed_texts([c.text for c in chunks])
    assert len(embeddings) == 2
    assert len(embeddings[0]) == 384

    results = hybrid_search_memory(
        chunks,
        embeddings,
        "Can a person arrested without warrant get bail in a non-bailable offence?",
        top_k=5,
        verified_only=True,
    )
    assert len(results) == 1
    assert results[0].chunk_id == "LawPack-497"

    ref = results[0].to_citation_ref()
    assert ref.chunk_id == "LawPack-497"
    assert ref.status == "verified"
    assert "released on bail" in ref.excerpt


def test_reciprocal_rank_fusion_boosts_explicit_provision_number():
    candidates = {
        "CrPC-378": {
            "source_type": "statute",
            "citation": "Section 378 CrPC",
            "authority": "Code of Criminal Procedure",
            "jurisdiction": "Pakistan",
            "status": "verified",
            "source_url": "",
            "text": "Theft provision",
        },
        "CrPC-497": {
            "source_type": "statute",
            "citation": "Section 497 CrPC",
            "authority": "Code of Criminal Procedure",
            "jurisdiction": "Pakistan",
            "status": "verified",
            "source_url": "",
            "text": "Bail provision",
        },
    }

    results = reciprocal_rank_fusion(
        candidates=candidates,
        fts_order=["CrPC-378", "CrPC-497"],
        vec_order=[],
        query="What does Section 497 say?",
        top_k=2,
    )

    assert [result.chunk_id for result in results] == ["CrPC-497", "CrPC-378"]
