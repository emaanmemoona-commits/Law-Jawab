# Law-Jawab AI & Retrieval Evaluation Report

- **Mode:** `live-ollama`
- **Total Benchmark Cases:** 15
- **Retrieval Hit@5 Accuracy:** 9/12 (75.0%)
- **Citation Integrity & Anti-Hallucination Rate:** 1/2 (50.0%)
- **Unanswerable Query Refusal Accuracy:** 3/3 (100.0%)
- **Average Pipeline Latency:** 7436.24 ms

## Case-by-Case Results
- `RET-01` (retrieval): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497-p2', 'Constitution-280-p1', 'CrPC-86', 'Constitution-1A-p1', 'CrPC-497-p5']`
- `RET-02` (retrieval): **MISS** | Expected `['PPC-378']` | Top-5 `['CrPC-345-p2', 'CrPC-235-p5', 'CrPC-260-p2', 'CrPC-110', 'Constitution-280-p1']`
- `RET-03` (retrieval): **PASS** | Expected `['PPC-379']` | Top-5 `['PPC-379', 'Constitution-280-p1', 'PPC-380', 'Constitution-175A-p1', 'PPC-393']`
- `RET-04` (retrieval): **PASS** | Expected `['Constitution-10']` | Top-5 `['Constitution-243', 'CrPC-561A-p1', 'Constitution-246', 'Constitution-10-p3', 'Constitution-280-p1']`
- `RET-05` (retrieval): **MISS** | Expected `['Constitution-10A']` | Top-5 `['Constitution-174', 'Constitution-280-p1', 'Constitution-1A-p1', 'Constitution-187', 'Constitution-203F-p3']`
- `RET-06` (retrieval): **PASS** | Expected `['Constitution-199']` | Top-5 `['Constitution-1A-p1', 'Constitution-199-p1', 'Constitution-185', 'CrPC-439', 'Constitution-199-p3']`
- `RET-07` (retrieval): **MISS** | Expected `['PLD-2022-SC-112-para-1']` | Top-5 `['CrPC-4-p2', 'CrPC-496', 'Constitution-280-p1', 'CrPC-497-p2', 'PPC-499-p2']`
- `RET-08` (retrieval): **PASS** | Expected `['PPC-302']` | Top-5 `['PPC-302', 'PPC-307', 'PPC-316', 'Constitution-280-p1', 'PPC-324']`
- `RET-09` (retrieval): **PASS** | Expected `['CrPC-154']` | Top-5 `['CrPC-154', 'CrPC-157', 'Constitution-280-p1', 'CrPC-155', 'PPC-499-p2']`
- `RET-10` (retrieval): **PASS** | Expected `['PPC-420']` | Top-5 `['PPC-420', 'Constitution-280-p1', 'PPC-424', 'Constitution-1A-p1', 'PPC-421']`
- `CIT-01` (citation_integrity): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497-p2', 'CrPC-497-p1', 'CrPC-497-p3', 'PPC-212', 'CrPC-497-p5']`
- `CIT-02` (citation_integrity): **PASS** | Expected `['CrPC-498']` | Top-5 `['CrPC-498', 'CrPC-498A', 'Criminal-Petition-No-58-K-of-2023-para-3', 'CrPC-491', 'Constitution-280-p1']`
- `UNANS-01` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-02` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-03` (unanswerable): **PASS** | Honest refusal verified
