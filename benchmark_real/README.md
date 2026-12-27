# Real-log benchmark (`benchmark_real/`)

105 **real** test-failure log excerpts collected from public GitHub issues,
kept separate from the 54 synthetic cases in `../benchmark/` (untouched).
No excerpt was synthesized or rewritten; the only edits are truncation to a
window around the failure and the redactions recorded per case.

## Contents

| File | What |
|---|---|
| `cases.json` | 105 cases: log excerpt, source URL/repo/license/commit SHA, ground-truth category + rationale, redaction record, split |
| `collect.py` | Reproducible collector (GitHub Search API → excerpt → review labels → select/split) |
| `labels.json` | Manual review overrides (4 cases) applied on top of proposed labels |
| `collection_log.json` | Every collection attempt, incl. failures, plus rejection counts |
| `evaluate.py` | Offline evaluation against `triage_agent.parsers` (+ scripted mock) |
| `results.json` / `results.csv` / `RESULTS.md` | Evaluation output |

## Provenance and method

- Source: unauthenticated GitHub Search API (`search/issues`, 33 queries in
  `collect.py`), issue bodies that paste real pytest/Jest/Vitest/cargo/go
  test output. Issues created 2022-05-24 … 2026-12-27, 95 distinct repos.
- The excerpt is the densest window (≤45 lines, ≤4000 chars) around
  failure-signature lines; markdown tables/prose-heavy windows, near
  duplicates (same repo + primary error) and excerpts whose primary line is
  not error-like were filtered out. Selection is category round-robin with a
  per-repo cap of 2 and an `unknown` cap, so category counts are roughly
  balanced — **not** natural prevalence.
- Ground truth: proposed from the primary diagnostic's semantics by rules
  written independently of `triage_agent.parsers`, then every selected case
  was reviewed (repo, primary error, excerpt); 4 labels were overridden in
  `labels.json` with reasons. Each case stores `expected.rationale`.
- Split: dev 53 / eval 52, assigned by repo group so no repo appears in both
  splits, stratified by language.
- License: SPDX id scraped from the public repo page (`spdxId`); the issue
  text itself is under GitHub's terms, and excerpts are short factual log
  snippets kept with attribution (source URL) for benchmarking.
- Redaction: emails, `/home/<user>` / `/Users/<user>` / `C:\Users\<user>`
  paths, URL credentials, known token prefixes, bearer/basic auth and
  secret-looking assignments are masked; each case records what was applied
  (24/105 cases had redactions, mostly home paths) and a residual scan
  result (`clean` for all 105; re-verified independently after build).

## Coverage

| Language | Cases | Framework hints |
|---|---:|---|
| Python | 30 | pytest 30 |
| JavaScript | 20 | jest/vitest |
| TypeScript | 15 | jest/vitest/tsc |
| Rust | 20 | cargo 20 |
| Go | 20 | go test 20 |

Categories: assertion_failure 16, unknown 14, compilation_error 11,
null_reference 11, timeout 8, index_error 8, dependency_error 8,
import_error 8, resource_exhaustion 7, flaky_test 6, type_mismatch 6,
configuration_error 2, **environment_mismatch 0** (see shortfalls).

## Results (summary; see RESULTS.md)

Rule parser (`triage_agent.parsers.parse_failure_log`, auto framework
detection): **83.8% category accuracy overall** (dev 90.6%, eval 76.9%),
16.2% confident-wrong, 3.8% unknown, mean latency ≈0.88 ms/case.
Per language, Go scored 95.0%, Python 93.3%, JavaScript 85.0%, Rust 75.0%
and TypeScript 60.0%. The scripted mock scored identically on category.
**No live LLM was run.**

Only dev examples informed the rule changes. The parser assigned specific
categories to 10 of 14 cases labeled unknown and classified three assertion
failures as compilation errors. Python framework agreement was 63.3%.

## Shortfalls and failed attempts (honest limits)

- **environment_mismatch: 0 cases.** Three targeted queries
  (`requires Python`, `Unsupported engine`, `requires rustc`) produced no
  candidate whose excerpt both passed the log-likeness filter and fit the
  category. configuration_error reached only 2 cases for similar reasons.
- **Commit SHA: only 2/105.** Issue bodies rarely link a full commit SHA;
  `source.commit_sha` is `null` otherwise rather than guessed.
- **License undetermined: 20/105** (`unknown` 12 = no SPDX id on the repo
  page, `NOASSERTION` 8 = GitHub could not classify, e.g. dual/custom).
  The remaining 85: MIT 40, Apache-2.0 23, GPL-3.0 8, AGPL-3.0 6,
  BSD-3-Clause 4, GPL-2.0 2, BSD-2-Clause 1, LGPL-2.1 1.
- **Public CI logs were not collectable unauthenticated**: GitHub Actions
  run-log download returned HTTP 403 and code search HTTP 401 (recorded in
  `collection_log.json`). So all cases are issue-pasted logs, which biases
  toward failures someone bothered to report and toward excerpted (possibly
  trimmed by the reporter) output. `raw.githubusercontent.com` also timed
  out from this network, so licenses come from repo pages, not LICENSE files.
- GitHub search strips most punctuation, so queries like `"--- FAIL:"`
  match loosely; of 3,300 returned issues, 1,324 had no failure signature
  in the body, 198 were language mismatches, 150 duplicates — 1,602
  candidates survived to selection (see `collection_log.json`).
- **No passing-log negative cases**, so false positives on passing logs are
  not measured; "confident-wrong" is the false-alarm metric instead.
- Labels are single-reviewer judgments on excerpts; borderline calls
  (e.g. TS2307 as dependency vs compilation, `NoneType` TypeErrors as
  type_mismatch vs null_reference) follow the rationale recorded per case
  and could reasonably be labeled the other way.
- Some excerpts contain multiple failures (real summary output); the label
  follows the primary/last diagnostic, which a triage tool might not pick.

## Reproduce

```bash
python3 benchmark_real/collect.py candidates   # network; responses cached in benchmark_real/.cache/ (gitignored)
python3 benchmark_real/collect.py build        # labels.json + selection -> cases.json, collection_log.json
python3 benchmark_real/evaluate.py             # offline -> results.json/csv, RESULTS.md
```

Unauthenticated search is limited to 10 requests/minute; the collector
sleeps between queries and caches every response. Set `GITHUB_TOKEN` to
raise limits (optional). Re-collection later will return different issues;
`cases.json` is the frozen snapshot these results describe.
