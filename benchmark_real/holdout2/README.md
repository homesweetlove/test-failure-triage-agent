# Holdout2 — independent evaluation set

35 real failure-log excerpts from public GitHub issues created 2019-01-30 … 2021-12-25, collected with `collect.py` in this directory (15 unauthenticated GitHub Search API queries; see `collection_log.json`).

## Independence and provenance

- **No overlap with the original 105**: queries were restricted to `created:2019-01-01..2021-12-31` (original used `created:>2022-01-01`), and any repo or issue URL in `../cases.json` was excluded outright (14 candidates rejected for overlap). Verified: 0 shared URLs, 0 shared repos, 1 case per repo within holdout2.
- **Licenses**: permissive only — Apache-2.0 8, BSD-2-Clause 1, BSD-3-Clause 6, MIT 20. SPDX id scraped from the public repo page (`spdxId`), recorded per case in `source.license` / `source.license_source`; issue text itself is under GitHub's terms, excerpts are short factual log snippets kept with attribution (source URL).
- **Labels**: proposed from the primary diagnostic's semantics by `../collect.py:propose_category` (independent of `triage_agent.parsers`), then every selected case was manually reviewed. `labels.json` records 5 category overrides (all generic-FAIL/unknown proposals whose excerpt plainly showed an expected/actual assertion mismatch, plus 1 unknown kept with a reviewed rationale) and 3 exclusions (multi-error excerpts with no single primary category). Each case stores `expected.rationale`.
- **Redaction**: same masking as the original benchmark (emails, home/Windows user paths, URL credentials, token prefixes, bearer/basic auth, secret assignments), applied to the log and to title/primary_error/rationale metadata; residual scan clean on all 35 full records (8 cases had redactions applied).
- **No tuning**: parser rules were not changed using this set; `evaluate.py` here was run once after selection was frozen.

## Coverage

| Language | Cases |
|---|---:|
| go | 7 |
| javascript | 7 |
| python | 7 |
| rust | 7 |
| typescript | 7 |

Categories: assertion_failure 10, compilation_error 6, null_reference 4, unknown 4, type_mismatch 3, index_error 2, dependency_error 2, import_error 2, timeout 1, flaky_test 1. No resource_exhaustion, configuration_error or environment_mismatch cases were selected; category counts are round-robin balanced, not natural prevalence.

## Results (rules, current parser, untuned)

Only the rule-based parser was evaluated. No real LLM was run.

| Slice | N | Category acc | Confident-wrong | Unknown | Framework agree | Test extracted | Mean ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| overall | 35 | 88.6% | 11.4% | 5.7% | 88.6% | 74.3% | 0.968 | 2.227 |
| lang:go | 7 | 85.7% | 14.3% | 14.3% | 100.0% | 85.7% | 0.796 | 1.768 |
| lang:javascript | 7 | 85.7% | 14.3% | 0.0% | 100.0% | 100.0% | 0.711 | 1.034 |
| lang:python | 7 | 85.7% | 14.3% | 14.3% | 85.7% | 71.4% | 1.460 | 3.048 |
| lang:rust | 7 | 100.0% | 0.0% | 0.0% | 85.7% | 42.9% | 0.755 | 0.954 |
| lang:typescript | 7 | 85.7% | 14.3% | 0.0% | 71.4% | 71.4% | 1.117 | 2.227 |

Errors (expected -> predicted):

- `holdout2-go-004` flaky_test -> timeout (https://github.com/envoyproxy/xds-relay/issues/98)
- `holdout2-js-006` unknown -> assertion_failure (https://github.com/testing-library/react-testing-library/issues/982)
- `holdout2-py-004` assertion_failure -> null_reference (https://github.com/celery/kombu/issues/1348)
- `holdout2-ts-003` unknown -> assertion_failure (https://github.com/dsherret/ts-nameof/issues/119)

## Limits

- Older issues (2019–2021) than the original set, so framework output formats skew older (e.g. pre-1.65 Rust panic format, Jest 26/27). That is the price of a disjoint time window.
- Single-reviewer labels; boundary calls (TS2307 dependency vs compilation, SyntaxError compilation vs configuration, NoneType TypeError type_mismatch vs null_reference, flaky vs timeout) follow the per-case rationale.
- Issue-pasted logs only (unauthenticated CI log download is not available), same bias as the original benchmark.
- Reproduce: `python3 benchmark_real/holdout2/collect.py candidates && python3 benchmark_real/holdout2/collect.py build && python3 benchmark_real/holdout2/evaluate.py` (collection needs network; evaluation is offline).
