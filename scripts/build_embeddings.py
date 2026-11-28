import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.chunker import LegalChunk, chunk_judgment, chunk_statute
from app.services.retrieval import EMBEDDING_DIM, embed_texts

LOCAL_DB_URL = "postgresql://lawjawab:lawjawab_dev_pass@localhost:5432/lawjawab"
OUTPUT_INDEX_PATH = ROOT_DIR / "data" / "embeddings_index.json"

STARTER_STATUTES = [
    (
        "PPC",
        "Pakistan Penal Code, 1860",
        "https://pakistancode.gov.pk",
        (
            "Section 302. Punishment of qatl-i-amd.\nWhoever commits qatl-i-amd shall be punished with death or imprisonment for life.\n\n"
            "Section 378. Theft.\nWhoever, intending to take dishonestly any movable property out of the possession of any person without consent, commits theft.\n\n"
            "Section 379. Punishment for theft.\nWhoever commits theft shall be punished with imprisonment up to three years, or fine, or both.\n\n"
            "Section 420. Cheating.\nWhoever cheats and dishonestly induces delivery of property shall be punished up to seven years and fine."
        ),
    ),
    (
        "CrPC",
        "Code of Criminal Procedure, 1898",
        "https://pakistancode.gov.pk",
        (
            "Section 154. Information in cognizable cases.\nEvery information relating to a cognizable offence given orally to an officer in charge of a police station shall be reduced to writing.\n\n"
            "Section 497. When bail may be taken in case of non-bailable offence.\nWhen any person accused of any non-bailable offence is arrested without warrant, he may be released on bail unless guilty of an offence punishable with death or imprisonment for life.\n\n"
            "Section 498. Power to direct admission to bail.\nThe High Court or Court of Session may direct any person to be admitted to bail or reduce bail."
        ),
    ),
    (
        "Constitution-1973",
        "Constitution of Pakistan, 1973",
        "https://na.gov.pk",
        (
            "Article 10. Safeguards as to arrest and detention.\nEvery arrested person shall be informed of grounds of arrest and produced before a magistrate within 24 hours.\n\n"
            "Article 10A. Right to fair trial.\nIn any civil or criminal charge a person shall be entitled to a fair trial and due process.\n\n"
            "Article 199. Jurisdiction of High Court.\nA High Court may on application of an aggrieved party issue writs where no other adequate remedy exists."
        ),
    ),
]

def collect_chunks() -> list[LegalChunk]:
    chunks: list[LegalChunk] = []
    processed = ROOT_DIR / "data" / "processed"
    if processed.exists():
        for jf in sorted(processed.glob("*.json")):
            for item in json.loads(jf.read_text(encoding="utf-8")):
                if item.get("source_type") == "judgment":
                    chunks.extend(chunk_judgment(citation=item["citation"], case_title=item["title"], court=item.get("court", "Supreme Court"), raw_text=item["text"], status=item.get("status", "unverified"), source_url=item.get("source_url", "")))
                else:
                    chunks.extend(chunk_statute(short_title=item["short_title"], full_title=item["title"], raw_text=item["text"], status=item.get("status", "unverified"), source_url=item.get("source_url", "")))
    if not chunks:
        for short_t, full_t, url, body in STARTER_STATUTES:
            chunks.extend(chunk_statute(short_title=short_t, full_title=full_t, raw_text=body, status="verified", source_url=url))
        chunks.extend(chunk_judgment(citation="PLD 2022 SC 112", case_title="Tariq Bashir v. The State", court="Supreme Court of Pakistan", raw_text="HELD:\nIn bailable offences bail is a right; in non-bailable offences outside the prohibitory clause of Section 497(1) CrPC, bail is a rule and refusal an exception.", status="verified", source_url="https://supremecourt.gov.pk"))
    return chunks

def sync_to_postgres(chunks: list[LegalChunk], vectors: list[list[float]]) -> bool:
    import psycopg
    from pgvector.psycopg import register_vector

    try:
        with psycopg.connect(LOCAL_DB_URL, connect_timeout=3) as conn:
            register_vector(conn)
            for c, v in zip(chunks, vectors, strict=True):
                conn.execute(
                    """
                    INSERT INTO legal_chunks (
                        chunk_id, source_type, citation, authority, jurisdiction,
                        status, source_url, text, embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        source_type = EXCLUDED.source_type,
                        citation = EXCLUDED.citation,
                        authority = EXCLUDED.authority,
                        jurisdiction = EXCLUDED.jurisdiction,
                        status = EXCLUDED.status,
                        source_url = EXCLUDED.source_url,
                        text = EXCLUDED.text,
                        embedding = EXCLUDED.embedding;
                    """,
                    (
                        c.chunk_id,
                        c.source_type,
                        c.citation,
                        c.authority,
                        c.jurisdiction,
                        c.status,
                        c.source_url,
                        c.text,
                        v,
                    ),
                )
        return True
    except psycopg.OperationalError as exc:
        print(f"[INFO] PostgreSQL unavailable ({exc}); saved local JSON index only.")
        return False

def main() -> None:
    chunks = collect_chunks()
    print(f"Collected {len(chunks)} legal chunks. Generating {EMBEDDING_DIM}-d embeddings...")
    vectors = embed_texts([c.text for c in chunks], allow_fallback=False)
    payload = [{"chunk_id": c.chunk_id, "source_type": c.source_type, "citation": c.citation, "authority": c.authority, "jurisdiction": c.jurisdiction, "status": c.status, "source_url": c.source_url, "text": c.text, "embedding": vec} for c, vec in zip(chunks, vectors, strict=True)]
    OUTPUT_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_INDEX_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[OK] Saved {len(payload)} embedded chunks to {OUTPUT_INDEX_PATH}")
    if sync_to_postgres(chunks, vectors):
        print(f"[OK] Synced {len(payload)} chunks to PostgreSQL.")

if __name__ == "__main__":
    main()
