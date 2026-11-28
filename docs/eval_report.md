# Law-Jawab AI & Retrieval Evaluation Report

- **Mode:** `deterministic-fast`
- **Total Benchmark Cases:** 15
- **Retrieval Hit@5 Accuracy:** 7/12 (58.3%)
- **Citation Integrity & Anti-Hallucination Rate:** 2/2 (100.0%)
- **Unanswerable Query Refusal Accuracy:** 3/3 (100.0%)
- **Average Pipeline Latency:** 639.23 ms

## Case-by-Case Results
- `RET-01` (retrieval): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497-p2', 'Constitution-280-p1', 'CrPC-86', 'Constitution-1A-p1', 'CrPC-497-p5']`
- `RET-02` (retrieval): **MISS** | Expected `['PPC-378']` | Top-5 `['CrPC-345-p2', 'CrPC-110', 'Constitution-280-p1', 'CrPC-196', 'Constitution-175A-p1']`
- `RET-03` (retrieval): **PASS** | Expected `['PPC-379']` | Top-5 `['PPC-379', 'Constitution-280-p1', 'PPC-380', 'Constitution-175A-p1', 'PPC-393']`
- `RET-04` (retrieval): **PASS** | Expected `['Constitution-10']` | Top-5 `['Constitution-10-p3', 'Constitution-280-p1', 'CrPC-123-p3', 'Constitution-175A-p1', 'Constitution-1A-p1']`
- `RET-05` (retrieval): **MISS** | Expected `['Constitution-10A']` | Top-5 `['Constitution-174', 'Constitution-280-p1', 'Constitution-1A-p1', 'Constitution-187', 'Constitution-203F-p3']`
- `RET-06` (retrieval): **PASS** | Expected `['Constitution-199']` | Top-5 `['Constitution-1A-p1', 'Constitution-199-p1', 'CrPC-185', 'Constitution-280-p1', 'Constitution-175A-p1']`
- `RET-07` (retrieval): **MISS** | Expected `['PLD-2022-SC-112-para-1']` | Top-5 `['CrPC-496', 'Constitution-280-p1', 'CrPC-497-p2', 'PPC-499-p2', 'CrPC-498A']`
- `RET-08` (retrieval): **MISS** | Expected `['PPC-302']` | Top-5 `['PPC-316', 'Constitution-280-p1', 'PPC-324', 'Constitution-175A-p1', 'PPC-312']`
- `RET-09` (retrieval): **MISS** | Expected `['CrPC-154']` | Top-5 `['CrPC-157', 'Constitution-280-p1', 'CrPC-155', 'PPC-499-p2', 'CrPC-173-p1']`
- `RET-10` (retrieval): **PASS** | Expected `['PPC-420']` | Top-5 `['PPC-420', 'Constitution-280-p1', 'PPC-424', 'Constitution-1A-p1', 'PPC-421']`
- `CIT-01` (citation_integrity): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497-p1', 'Constitution-280-p1', 'CrPC-497-p2', 'Constitution-1A-p1', 'CrPC-498A']`
- `CIT-02` (citation_integrity): **PASS** | Expected `['CrPC-498']` | Top-5 `['CrPC-498', 'Constitution-280-p1', 'CrPC-498A', 'Constitution-1A-p1', 'CrPC-497-p1']`
- `UNANS-01` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-02` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-03` (unanswerable): **PASS** | Honest refusal verified
