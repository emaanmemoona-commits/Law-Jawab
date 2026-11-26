# Law-Jawab AI & Retrieval Evaluation Report

- **Mode:** `deterministic-fast`
- **Total Benchmark Cases:** 15
- **Retrieval Hit@5 Accuracy:** 12/12 (100.0%)
- **Citation Integrity & Anti-Hallucination Rate:** 2/2 (100.0%)
- **Unanswerable Query Refusal Accuracy:** 3/3 (100.0%)
- **Average Pipeline Latency:** 599.06 ms

## Case-by-Case Results
- `RET-01` (retrieval): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497', 'Constitution-1973-10', 'PLD-2022-SC-112-para-1', 'CrPC-498', 'Constitution-1973-10A']`
- `RET-02` (retrieval): **PASS** | Expected `['PPC-378']` | Top-5 `['PPC-378', 'PPC-379', 'CrPC-497', 'PLD-2022-SC-112-para-1', 'PPC-420']`
- `RET-03` (retrieval): **PASS** | Expected `['PPC-379']` | Top-5 `['PPC-379', 'PPC-378', 'PPC-302', 'PPC-420', 'CrPC-154']`
- `RET-04` (retrieval): **PASS** | Expected `['Constitution-1973-10']` | Top-5 `['Constitution-1973-10', 'PPC-379', 'PPC-378', 'CrPC-497', 'PLD-2022-SC-112-para-1']`
- `RET-05` (retrieval): **PASS** | Expected `['Constitution-1973-10A']` | Top-5 `['Constitution-1973-10A', 'Constitution-1973-199', 'Constitution-1973-10', 'PLD-2022-SC-112-para-1', 'CrPC-497']`
- `RET-06` (retrieval): **PASS** | Expected `['Constitution-1973-199']` | Top-5 `['Constitution-1973-199', 'CrPC-498', 'CrPC-497', 'CrPC-154', 'PLD-2022-SC-112-para-1']`
- `RET-07` (retrieval): **PASS** | Expected `['PLD-2022-SC-112-para-1']` | Top-5 `['CrPC-497', 'PLD-2022-SC-112-para-1', 'CrPC-498', 'Constitution-1973-199', 'Constitution-1973-10']`
- `RET-08` (retrieval): **PASS** | Expected `['PPC-302']` | Top-5 `['PPC-302', 'PPC-379', 'PPC-420', 'PPC-378', 'CrPC-154']`
- `RET-09` (retrieval): **PASS** | Expected `['CrPC-154']` | Top-5 `['CrPC-154', 'CrPC-497', 'CrPC-498', 'PPC-378', 'PPC-379']`
- `RET-10` (retrieval): **PASS** | Expected `['PPC-420']` | Top-5 `['PPC-420', 'PPC-379', 'PPC-378', 'PPC-302', 'Constitution-1973-199']`
- `CIT-01` (citation_integrity): **PASS** | Expected `['CrPC-497']` | Top-5 `['CrPC-497', 'PLD-2022-SC-112-para-1', 'CrPC-498', 'PPC-302', 'PPC-379']`
- `CIT-02` (citation_integrity): **PASS** | Expected `['CrPC-498']` | Top-5 `['CrPC-498', 'CrPC-497', 'Constitution-1973-199', 'PLD-2022-SC-112-para-1', 'CrPC-154']`
- `UNANS-01` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-02` (unanswerable): **PASS** | Honest refusal verified
- `UNANS-03` (unanswerable): **PASS** | Honest refusal verified
