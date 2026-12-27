# Real-log benchmark results

105 real failure-log excerpts from public GitHub issues (see README.md for provenance and limits).

**`rules+mock` is a scripted deterministic mock, not a real LLM.** No real LLM was run.

## rules

| Slice | N | Category acc | Confident-wrong (FP) | Unknown | Framework agree | Test extracted | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overall | 105 | 83.8% | 16.2% | 3.8% | 85.7% | 54.3% | 0.880 | 1.958 |
| split:dev | 53 | 90.6% | 9.4% | 3.8% | 88.7% | 52.8% | 0.878 | 1.958 |
| split:eval | 52 | 76.9% | 23.1% | 3.8% | 82.7% | 55.8% | 0.882 | 2.118 |
| lang:go | 20 | 95.0% | 5.0% | 10.0% | 100.0% | 85.0% | 0.718 | 2.344 |
| lang:javascript | 20 | 85.0% | 15.0% | 0.0% | 100.0% | 85.0% | 0.881 | 1.827 |
| lang:python | 30 | 93.3% | 6.7% | 3.3% | 63.3% | 50.0% | 1.056 | 1.865 |
| lang:rust | 20 | 75.0% | 25.0% | 0.0% | 95.0% | 5.0% | 0.814 | 2.118 |
| lang:typescript | 15 | 60.0% | 40.0% | 6.7% | 80.0% | 46.7% | 0.828 | 2.587 |

Per-category (overall):

| Category | Support | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| assertion_failure | 16 | 17 | 76.5% | 81.2% | 78.8% |
| compilation_error | 11 | 12 | 75.0% | 81.8% | 78.3% |
| configuration_error | 2 | 2 | 100.0% | 100.0% | 100.0% |
| dependency_error | 8 | 11 | 72.7% | 100.0% | 84.2% |
| flaky_test | 6 | 7 | 85.7% | 100.0% | 92.3% |
| import_error | 8 | 8 | 100.0% | 100.0% | 100.0% |
| index_error | 8 | 10 | 80.0% | 100.0% | 88.9% |
| null_reference | 11 | 13 | 84.6% | 100.0% | 91.7% |
| resource_exhaustion | 7 | 6 | 100.0% | 85.7% | 92.3% |
| timeout | 8 | 8 | 87.5% | 87.5% | 87.5% |
| type_mismatch | 6 | 7 | 85.7% | 100.0% | 92.3% |
| unknown | 14 | 4 | 100.0% | 28.6% | 44.4% |

Confusions (expected -> predicted, errors only):

- assertion_failure -> compilation_error: 3
- compilation_error -> dependency_error: 1
- compilation_error -> flaky_test: 1
- resource_exhaustion -> timeout: 1
- timeout -> assertion_failure: 1
- unknown -> assertion_failure: 3
- unknown -> dependency_error: 2
- unknown -> index_error: 2
- unknown -> null_reference: 2
- unknown -> type_mismatch: 1

## rules+mock

| Slice | N | Category acc | Confident-wrong (FP) | Unknown | Framework agree | Test extracted | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overall | 105 | 83.8% | 16.2% | 3.8% | n/a | 54.3% | 1.391 | 2.649 |
| split:dev | 53 | 90.6% | 9.4% | 3.8% | n/a | 52.8% | 1.385 | 2.652 |
| split:eval | 52 | 76.9% | 23.1% | 3.8% | n/a | 55.8% | 1.397 | 2.526 |
| lang:go | 20 | 95.0% | 5.0% | 10.0% | n/a | 85.0% | 1.189 | 2.972 |
| lang:javascript | 20 | 85.0% | 15.0% | 0.0% | n/a | 85.0% | 1.437 | 2.326 |
| lang:python | 30 | 93.3% | 6.7% | 3.3% | n/a | 50.0% | 1.626 | 2.649 |
| lang:rust | 20 | 75.0% | 25.0% | 0.0% | n/a | 5.0% | 1.277 | 2.728 |
| lang:typescript | 15 | 60.0% | 40.0% | 6.7% | n/a | 46.7% | 1.280 | 3.068 |

Per-category (overall):

| Category | Support | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| assertion_failure | 16 | 17 | 76.5% | 81.2% | 78.8% |
| compilation_error | 11 | 12 | 75.0% | 81.8% | 78.3% |
| configuration_error | 2 | 2 | 100.0% | 100.0% | 100.0% |
| dependency_error | 8 | 11 | 72.7% | 100.0% | 84.2% |
| flaky_test | 6 | 7 | 85.7% | 100.0% | 92.3% |
| import_error | 8 | 8 | 100.0% | 100.0% | 100.0% |
| index_error | 8 | 10 | 80.0% | 100.0% | 88.9% |
| null_reference | 11 | 13 | 84.6% | 100.0% | 91.7% |
| resource_exhaustion | 7 | 6 | 100.0% | 85.7% | 92.3% |
| timeout | 8 | 8 | 87.5% | 87.5% | 87.5% |
| type_mismatch | 6 | 7 | 85.7% | 100.0% | 92.3% |
| unknown | 14 | 4 | 100.0% | 28.6% | 44.4% |

Confusions (expected -> predicted, errors only):

- assertion_failure -> compilation_error: 3
- compilation_error -> dependency_error: 1
- compilation_error -> flaky_test: 1
- resource_exhaustion -> timeout: 1
- timeout -> assertion_failure: 1
- unknown -> assertion_failure: 3
- unknown -> dependency_error: 2
- unknown -> index_error: 2
- unknown -> null_reference: 2
- unknown -> type_mismatch: 1

## Reading the scores

- Category accuracy is exact match against the reviewed ground-truth category in cases.json (rationale per case).
- Confident-wrong = predicted a specific category that is not the truth; this is the false-alarm rate. There are no passing-log negative cases, so false positives on passing logs are NOT measured.
- Framework agreement compares parser auto-detection with the collector's framework hint, not an independent annotation.
- Latency is the median of 5 in-process runs per case on this machine; treat as order-of-magnitude only.
- Reproduce: `python3 benchmark_real/evaluate.py` (offline). Re-collect: `python3 benchmark_real/collect.py candidates && python3 benchmark_real/collect.py build` (network, cached).
