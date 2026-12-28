# Synthetic log benchmark

Reproduce with `.venv/bin/python scripts/run_benchmark.py --trusted-local`. This opts into pytest on the bundled Python sample in temporary copies. Omit the flag for analysis only. This synthetic benchmark uses saved Rust and Go logs. Separate CI tests generate real failures.

Trusted local execution enabled: True.

## Eval

| Condition | N | Category | File | Line | Test | Keyword | Patch | Regression | False success | Passing FP | Mean ms | p95 ms | Mean tokens | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Existing baseline approximation (parsers disabled) | 27 | 7.7% (26) | 0.0% (25) | 0.0% (25) | 0.0% (24) | 0.0% (25) | n/a | n/a | n/a | 0.0% (1) | 0.00013 | 0.00027 | 0.0 | 0 |
| B · Rules | 27 | 96.2% (26) | 92.0% (25) | 92.0% (25) | 95.8% (24) | 92.0% (25) | n/a | n/a | n/a | 0.0% (1) | 0.39324 | 0.93923 | 0.0 | 0 |
| C · Rules + mock provider / MockLLM fixture | 27 | 96.2% (26) | 92.0% (25) | 92.0% (25) | 95.8% (24) | 92.0% (25) | 100.0% (1) | 100.0% (1) | 0.0% (1) | 0.0% (1) | 34.15453 | 0.43536 | 272.6 | 4 |
| D · Real LLM | not_run |
| E · Real LLM + verification | not_run |

## Dev

| Condition | N | Category | File | Line | Test | Keyword | Patch | Regression | False success | Passing FP | Mean ms | p95 ms | Mean tokens | Tools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · Existing baseline approximation (parsers disabled) | 27 | 3.8% (26) | 0.0% (25) | 0.0% (25) | 0.0% (23) | 0.0% (25) | n/a | n/a | n/a | 0.0% (1) | 0.00013 | 0.00023 | 0.0 | 0 |
| B · Rules | 27 | 96.2% (26) | 96.0% (25) | 96.0% (25) | 100.0% (23) | 96.0% (25) | n/a | n/a | n/a | 0.0% (1) | 0.20121 | 0.31774 | 0.0 | 0 |
| C · Rules + mock provider / MockLLM fixture | 27 | 96.2% (26) | 96.0% (25) | 96.0% (25) | 100.0% (23) | 96.0% (25) | n/a | n/a | n/a | 0.0% (1) | 0.25428 | 0.48975 | 177.1 | 0 |
| D · Real LLM | not_run |
| E · Real LLM + verification | not_run |

## Reading the scores

- A approximates pre-existing capability by returning unknown with no parse or failure alert. B uses automatic framework detection. C scores the same analysis via the mock provider, adding the scripted MockLLM tool loop only where bundled source exists. D and E were not run. No API key supplied. Offline benchmark.
- Parentheses show denominators. Category uses failures including unknown. File, line and first test score exact matches separately where annotated. Keyword checks a manually selected case-insensitive substring in root cause candidates. This measures diagnostic overlap, not causal understanding.
- Patch measures focused pytest passes for applied proposals. Regression requires a full suite pass with all original tests accounted for. False success counts unsupported verification claims among success claims. Passing FP counts failure reports among passing logs. Empty denominators yield n/a.
- Latency measures wall time per case including any verification, with nearest-rank p95. Timings vary across runs. Case order and predictions are deterministic. Tokens are mock estimates (characters / 4) averaged over all cases. Tools count total model-requested calls.
