# Real-log benchmark results

93 of 105 real failure-log excerpts from public GitHub issues evaluated (see README.md for provenance and limits). 12 cases are skipped because their log text was removed in the 2026-12-28 license audit (metadata and labels retained in cases.json; manifest in license_audit.json): real-go-009, real-go-013, real-js-011, real-js-018, real-py-016, real-py-017, real-py-021, real-rs-001, real-rs-004, real-ts-005, real-ts-010, real-ts-011.

**`rules+mock` is a scripted deterministic mock, not a real LLM.** No real LLM was run.

## rules

| Slice | N | Category acc | Confident-wrong (FP) | Unknown | Framework agree | Test extracted | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overall | 93 | 86.0% | 14.0% | 3.2% | 84.9% | 53.8% | 0.858 | 1.887 |
| split:dev | 48 | 93.8% | 6.2% | 2.1% | 87.5% | 54.2% | 0.821 | 1.765 |
| split:eval | 45 | 77.8% | 22.2% | 4.4% | 82.2% | 53.3% | 0.898 | 2.096 |
| lang:go | 18 | 94.4% | 5.6% | 11.1% | 100.0% | 83.3% | 0.766 | 2.378 |
| lang:javascript | 18 | 88.9% | 11.1% | 0.0% | 100.0% | 83.3% | 0.874 | 1.772 |
| lang:python | 27 | 96.3% | 3.7% | 3.7% | 59.3% | 48.1% | 1.074 | 1.887 |
| lang:rust | 18 | 77.8% | 22.2% | 0.0% | 94.4% | 0.0% | 0.736 | 2.096 |
| lang:typescript | 12 | 58.3% | 41.7% | 0.0% | 83.3% | 58.3% | 0.667 | 1.106 |

Per-category (overall):

| Category | Support | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| assertion_failure | 15 | 13 | 92.3% | 80.0% | 85.7% |
| compilation_error | 11 | 12 | 75.0% | 81.8% | 78.3% |
| configuration_error | 2 | 2 | 100.0% | 100.0% | 100.0% |
| dependency_error | 7 | 10 | 70.0% | 100.0% | 82.4% |
| flaky_test | 4 | 5 | 80.0% | 100.0% | 88.9% |
| import_error | 7 | 7 | 100.0% | 100.0% | 100.0% |
| index_error | 7 | 9 | 77.8% | 100.0% | 87.5% |
| null_reference | 11 | 13 | 84.6% | 100.0% | 91.7% |
| resource_exhaustion | 6 | 5 | 100.0% | 83.3% | 90.9% |
| timeout | 7 | 8 | 87.5% | 100.0% | 93.3% |
| type_mismatch | 6 | 6 | 100.0% | 100.0% | 100.0% |
| unknown | 10 | 3 | 100.0% | 30.0% | 46.2% |

Confusions (expected -> predicted, errors only):

- assertion_failure -> compilation_error: 3
- compilation_error -> dependency_error: 1
- compilation_error -> flaky_test: 1
- resource_exhaustion -> timeout: 1
- unknown -> assertion_failure: 1
- unknown -> dependency_error: 2
- unknown -> index_error: 2
- unknown -> null_reference: 2

## rules+mock

| Slice | N | Category acc | Confident-wrong (FP) | Unknown | Framework agree | Test extracted | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overall | 93 | 86.0% | 14.0% | 3.2% | n/a | 53.8% | 1.386 | 2.476 |
| split:dev | 48 | 93.8% | 6.2% | 2.1% | n/a | 54.2% | 1.346 | 2.443 |
| split:eval | 45 | 77.8% | 22.2% | 4.4% | n/a | 53.3% | 1.429 | 2.476 |
| lang:go | 18 | 94.4% | 5.6% | 11.1% | n/a | 83.3% | 1.255 | 2.890 |
| lang:javascript | 18 | 88.9% | 11.1% | 0.0% | n/a | 83.3% | 1.414 | 2.282 |
| lang:python | 27 | 96.3% | 3.7% | 3.7% | n/a | 48.1% | 1.666 | 2.625 |
| lang:rust | 18 | 77.8% | 22.2% | 0.0% | n/a | 0.0% | 1.240 | 2.476 |
| lang:typescript | 12 | 58.3% | 41.7% | 0.0% | n/a | 58.3% | 1.132 | 1.810 |

Per-category (overall):

| Category | Support | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| assertion_failure | 15 | 13 | 92.3% | 80.0% | 85.7% |
| compilation_error | 11 | 12 | 75.0% | 81.8% | 78.3% |
| configuration_error | 2 | 2 | 100.0% | 100.0% | 100.0% |
| dependency_error | 7 | 10 | 70.0% | 100.0% | 82.4% |
| flaky_test | 4 | 5 | 80.0% | 100.0% | 88.9% |
| import_error | 7 | 7 | 100.0% | 100.0% | 100.0% |
| index_error | 7 | 9 | 77.8% | 100.0% | 87.5% |
| null_reference | 11 | 13 | 84.6% | 100.0% | 91.7% |
| resource_exhaustion | 6 | 5 | 100.0% | 83.3% | 90.9% |
| timeout | 7 | 8 | 87.5% | 100.0% | 93.3% |
| type_mismatch | 6 | 6 | 100.0% | 100.0% | 100.0% |
| unknown | 10 | 3 | 100.0% | 30.0% | 46.2% |

Confusions (expected -> predicted, errors only):

- assertion_failure -> compilation_error: 3
- compilation_error -> dependency_error: 1
- compilation_error -> flaky_test: 1
- resource_exhaustion -> timeout: 1
- unknown -> assertion_failure: 1
- unknown -> dependency_error: 2
- unknown -> index_error: 2
- unknown -> null_reference: 2

## Reading the scores

- Category accuracy is exact match against the reviewed ground-truth category in cases.json (rationale per case).
- Confident-wrong = predicted a specific category that is not the truth; this is the false-alarm rate. There are no passing-log negative cases, so false positives on passing logs are NOT measured.
- Framework agreement compares parser auto-detection with the collector's framework hint, not an independent annotation.
- Latency is the median of 5 in-process runs per case on this machine; treat as order-of-magnitude only.
- Reproduce: `python3 benchmark_real/evaluate.py` (offline). Re-collect: `python3 benchmark_real/collect.py candidates && python3 benchmark_real/collect.py build` (network, cached).
