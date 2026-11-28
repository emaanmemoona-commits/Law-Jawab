# Law-Jawab Frozen AI & Retrieval Configuration (Day 7 Release)

## 1. Frozen Model Stack

| Component | Frozen Selection | Parameters / Notes |
| :--- | :--- | :--- |
| **Primary Reasoning LLM** | `qwen2.5:7b` (via Ollama `http://localhost:11434`) | `format="json"`, closed-book system prompt (`docs/rag_prompt_v1.md`), `timeout=90s` |
| **Fast Fallback LLM** | `llama3.2:3b` (via Ollama `http://localhost:11434`) | Automatic fallback on timeout/unavailability; ~2x faster latency (~5.0–7.9s avg) |
| **Dense Embedding Model** | `sentence-transformers/all-MiniLM-L6-v2` | **384 dimensions**, L2-normalized vectors, cosine distance (`<=>` in `pgvector`) |
| **Lexical Search Engine** | PostgreSQL `tsvector` + `websearch_to_tsquery` | Weighted fields (`A`: citation, `B`: authority, `C`: body) ranked via `ts_rank_cd` |
| **Hybrid Rank Fusion** | Reciprocal Rank Fusion (RRF) | `k = 60`, exact provision identifier boost (`1.85x`), `verified` boost (`1.25x`), `superseded` excluded (`0.0x`) |

## 2. Local Ollama Model Benchmark (5-Question Legal JSON Schema Suite)

| Model | JSON Schema Compliance | Cold Start (Q1) | Warm Latency (Q2–Q5) | Overall Avg Latency |
| :--- | :--- | :--- | :--- | :--- |
| `qwen2.5:7b` | **5/5 (100%)** | 27.24s | 13.18s – 18.40s | **17.14s** |
| `llama3.2:3b` | **5/5 (100%)** | 18.65s | 4.91s – 6.86s | **7.98s** |

## 3. Indexed Corpus Coverage
- **Total Embedded Chunks:** `2,195` (`data/embeddings_index.json` + PostgreSQL `legal_chunks` sync)
- **Sources Covered:** 1,798 statutory provisions across Pakistani federal acts (`PPC`, `CrPC`, `Constitution of Pakistan`, `Contract Act`, `MFLO`, `Qanun-e-Shahadat`) + 5 Supreme Court judgments (`PLD 2022 SC 112`, etc.).
