import json, time, httpx, numpy as np
from sentence_transformers import SentenceTransformer

OLLAMA_URL = "http://localhost:11434/api/generate"
MODELS_TO_TEST = ["qwen2.5:7b", "llama3.2:3b"]
DB_CONN_STR = "postgresql://lawjawab:lawjawab_dev_pass@localhost:5432/lawjawab"

EVAL_QUESTIONS = [
    "Police arrested Ali without a warrant for theft under Section 379 PPC and his family seeks bail.",
    "A tenant refused to vacate a house after lease expiry despite a legal notice under the Contract Act.",
    "A woman filed a suit for dissolution of marriage by way of khula and maintenance in Family Court.",
    "An accused charged under Section 302 PPC seeks post-arrest bail on the ground of statutory delay.",
    "A citizen challenges an arbitrary government detention order under Article 199 of the Constitution.",
]

SAMPLE_PROVISIONS = [
    {"code": "PPC-378", "title": "Section 378 PPC - Theft", "text": "Whoever, intending to take dishonestly any movable property out of the possession of any person without that person's consent, moves that property in order to such taking, is said to commit theft."},
    {"code": "CrPC-497", "title": "Section 497 CrPC - Bail in non-bailable offence", "text": "When any person accused of any non-bailable offence is arrested or detained without warrant by an officer in charge of a police station, he may be released on bail, unless there appear reasonable grounds for believing that he has been guilty of an offence punishable with death or imprisonment for life."},
    {"code": "Const-10A", "title": "Article 10A Constitution - Right to fair trial", "text": "For the determination of his civil rights and obligations or in any criminal charge against him a person shall be entitled to a fair trial and due process."},
    {"code": "Const-199", "title": "Article 199 Constitution - High Court Jurisdiction", "text": "Subject to the Constitution, a High Court may, if it is satisfied that no other adequate remedy is provided by law, on the application of any aggrieved party, make an order directing a person performing functions in connection with the affairs of the Federation or a Province to refrain from doing anything he is not permitted by law to do."},
]

def benchmark_ollama():
    print("=== PART 1: OLLAMA MODEL BENCHMARK (5 EVAL QUESTIONS) ===")
    for model_name in MODELS_TO_TEST:
        print(f"\nTesting model: {model_name}")
        valid_json, total_time = 0, 0.0
        for idx, q in enumerate(EVAL_QUESTIONS, 1):
            prompt = f"Return ONLY valid JSON with keys 'legal_domain', 'key_facts', 'search_keywords' for: {q}"
            t0 = time.perf_counter()
            try:
                r = httpx.post(OLLAMA_URL, json={"model": model_name, "prompt": prompt, "format": "json", "stream": False}, timeout=90.0)
                r.raise_for_status()
                dt = time.perf_counter() - t0
                total_time += dt
                parsed = json.loads(r.json().get("response", ""))
                ok = all(k in parsed for k in ("legal_domain", "key_facts", "search_keywords"))
                valid_json += int(ok)
                print(f"  Q{idx}: {dt:.2f}s | Valid JSON: {ok} | Domain: {parsed.get('legal_domain')}")
            except Exception as e:
                dt = time.perf_counter() - t0
                total_time += dt
                print(f"  Q{idx}: FAILED ({dt:.2f}s) -> {e}")
        print(f"--> {model_name}: {valid_json}/5 valid JSON | Avg latency: {total_time/5:.2f}s")

def test_embeddings():
    print("\n=== PART 2: EMBEDDINGS (all-MiniLM-L6-v2, 384-D) & SIMILARITY ===")
    embedder = SentenceTransformer("all-MiniLM-L6-v2")
    vectors = embedder.encode([p["text"] for p in SAMPLE_PROVISIONS], normalize_embeddings=True)
    print(f"Encoded {len(vectors)} provisions -> shape: {vectors.shape}")
    query = "Can a person arrested without a warrant get bail in a non-bailable offence?"
    q_vec = embedder.encode([query], normalize_embeddings=True)[0]
    try:
        import psycopg
        from pgvector.psycopg import register_vector
        with psycopg.connect(DB_CONN_STR) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            register_vector(conn)
            conn.execute("DROP TABLE IF EXISTS prototype_provisions;")
            conn.execute("CREATE TABLE prototype_provisions (id SERIAL PRIMARY KEY, code TEXT, title TEXT, body TEXT, embedding vector(384));")
            for p, v in zip(SAMPLE_PROVISIONS, vectors):
                conn.execute("INSERT INTO prototype_provisions (code, title, body, embedding) VALUES (%s, %s, %s, %s);", (p["code"], p["title"], p["text"], v.tolist()))
            rows = conn.execute("SELECT code, title, 1 - (embedding <=> %s::vector) AS sim FROM prototype_provisions ORDER BY embedding <=> %s::vector LIMIT 3;", (q_vec.tolist(), q_vec.tolist())).fetchall()
            print("[PGVECTOR DB SUCCESS]")
            for r_idx, (c, t, s) in enumerate(rows, 1):
                print(f"  {r_idx}. [{c}] {t} (sim={s:.4f})")
    except Exception as db_err:
        print(f"[PGVECTOR DB NOT RUNNING - using in-memory cosine similarity] ({db_err})")
        scores = np.dot(vectors, q_vec)
        for r_idx, idx in enumerate(np.argsort(scores)[::-1][:3], 1):
            p = SAMPLE_PROVISIONS[idx]
            print(f"  {r_idx}. [{p['code']}] {p['title']} (sim={scores[idx]:.4f})")

if __name__ == "__main__":
    benchmark_ollama()
    test_embeddings()
