# Real-log benchmark (`benchmark_real/`)

105 **real** test-failure cases collected from public GitHub issues,
kept separate from the 54 synthetic cases in `../benchmark/` (untouched).
No excerpt was synthesized or rewritten; the only edits are truncation to a
window around the failure and the redactions recorded per case. After the
2026-12-28 license audit (below), **93 cases ship their log excerpt and 12
ship metadata/labels only** (`log: null` plus recollection instructions),
because their redistribution basis was unclear.

## Contents

| File | What |
|---|---|
| `cases.json` | 105 cases: log excerpt (null for 12 license-excluded cases, with `log_excluded` recollection instructions), source URL/repo/license/commit SHA, ground-truth category + rationale, redaction record, split |
| `collect.py` | Reproducible collector (GitHub Search API → excerpt → review labels → select/split) |
| `labels.json` | Manual review overrides (4 cases) applied on top of proposed labels |
| `collection_log.json` | Every collection attempt, incl. failures, plus rejection counts |
| `license_audit.json` | 2026-12-28 re-investigation of the 20 license-unconfirmed cases, redistribution assessment for all 105, excluded-log manifest |
| `sha_audit.json` | 2026-12-28 commit-SHA recovery: method + evidence per recovered SHA, candidates not adopted |
| `evaluate.py` | Offline evaluation against `triage_agent.parsers` (+ scripted mock); skips log-excluded cases |
| `results.json` / `results.csv` / `RESULTS.md` | Evaluation output (93 evaluated cases) |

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
- License: SPDX id scraped from the public repo page (`spdxId`) at
  collection, then re-audited 2026-12-28 (see "License audit" below and
  `license_audit.json`). Copyright in an issue body belongs in the first
  instance to the poster; a repo's software license covers the repo's code
  and does not by itself license issue text, and GitHub's terms are not a
  general redistribution grant for a standalone dataset. Kept excerpts are
  short, factual, truncated, redacted log snippets with per-case source
  attribution; that residual risk is why cases with no clear grant had
  their log text removed. This is a good-faith assessment, not legal advice.
- Commit SHA: recovered for 50/105 cases in the 2026-12-28 audit (see
  `sha_audit.json`); `source.commit_sha` is `null` otherwise rather than
  guessed.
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
Counts above are all 105 cases; the 93 evaluated cases (log present) are
dev 48 / eval 45, Python 27, JavaScript 18, TypeScript 12, Rust 18, Go 18.

## License audit (2026-12-28)

The 20 cases whose repo license was unconfirmed at collection (`unknown`
12, `NOASSERTION` 8; 18 distinct repos) were re-investigated via the
unauthenticated GitHub license API (`api.github.com/repos/{owner}/{repo}/license`),
repo pages, LICENSE/copyright file text, and package manifests. Full
per-case findings, evidence URLs and assessments are in
`license_audit.json`. Summary:

- **Resolved: 11/20 cases.** MIT 5 (incl. short-form and manifest-declared),
  MIT-mixed-per-file 1 (pyFAI), Apache-2.0 1 (cloudflare/boring crate;
  README dual-licenses contributions Apache-2.0/MIT, THIRD_PARTY covers
  vendored BoringSSL/OpenSSL), GPL-3.0-or-later source / CC0 assets 1
  (mpfb2), CC-BY-NC-SA-4.0 2 (MistHelper), and elastic/beats 1, which is
  Apache-2.0 outside `x-pack` and Elastic License inside it
  (path-dependent). GitHub's `NOASSERTION` mostly meant its classifier
  could not match custom/short/mixed license text, not that none exists.
- **Still unknown: 9/20 cases.** No LICENSE file, README license section,
  or manifest license field found; one repo (pokeemerald-rs) intentionally
  ships no license. Default copyright applies — no redistribution grant.
- **Log text removed: 12 cases** — the 9 still-unknown, the 2
  CC-BY-NC-SA-4.0 cases (NonCommercial + ShareAlike is incompatible with
  unrestricted public redistribution), and elastic/beats (which license
  covers the excerpt cannot be determined, and the Elastic License is
  source-available with restrictions). These keep metadata, expected
  label, source URL and per-case recollection instructions
  (`log_excluded` in `cases.json`; manifest in `license_audit.json`).
  Note `expected.primary_error`/rationale still quote the primary
  diagnostic line, as metadata was preserved.
- **All 105 by tier after audit:** permissive 75 (MIT/Apache-2.0/BSD),
  copyleft 18 (GPL/AGPL/LGPL), CC-BY-NC-SA-4.0 2, mixed Elastic 1,
  unknown 9. Permissive and copyleft licenses permit redistribution
  subject to their conditions (notices; for copyleft also license text,
  source availability, and AGPL network terms where they apply). Kept
  excerpts carry per-case license id + source attribution and are **not**
  relicensed under this project's Apache-2.0 license; redistributors must
  honour the per-case terms. See the issue-text caveat above — it applies
  to every tier.

## Results (summary; see RESULTS.md)

Rule parser (`triage_agent.parsers.parse_failure_log`, auto framework
detection) on the 93 cases with log text: **86.0% category accuracy
overall** (dev 93.8%, eval 77.8%), 14.0% confident-wrong, 3.2% unknown,
mean latency 0.858 ms/case. Per language, Python scored 96.3%, Go 94.4%,
JavaScript 88.9%, Rust 77.8% and TypeScript 58.3%. The scripted mock
scored identically on category. **No live LLM was run.** Before the
license audit excluded 12 logs, the same evaluation over all 105 cases
scored [83.8% overall](ERROR_ANALYSIS.md) (88/105, dev 48/53, eval 40/52).
The denominators differ, so do not compare directly.

On the independent [holdout2](holdout2/README.md), untuned rules scored
88.6% (31/35), with 11.4% confident-wrong (4/35). This older sample has
no resource exhaustion, configuration error or environment mismatch cases.

Only dev examples informed the rule changes. The parser assigned specific
categories to 7 of 10 evaluated cases labeled unknown and classified three
assertion failures as compilation errors. Python framework agreement was
59.3%.

## Shortfalls and failed attempts (honest limits)

- **environment_mismatch: 0 cases.** Three targeted queries
  (`requires Python`, `Unsupported engine`, `requires rustc`) produced no
  candidate whose excerpt both passed the log-likeness filter and fit the
  category. configuration_error reached only 2 cases for similar reasons.
- **Commit SHA: 50/105** (2 at collection + 48 recovered 2026-12-28; see
  `sha_audit.json` for method/evidence per SHA). Recovery required the
  SHA to be stated in the issue title/body (explicit commit/main-at/
  checkout/version statement, expanded and verified via the commit page)
  or to be the `head_sha` of a failing Actions run linked in the body;
  every adopted case was re-verified against the live issue via the
  GitHub API. Blob permalinks, other repos' commits, toolchain hashes,
  deleted runs and unresolvable stated commits were not adopted, and
  fixing-PR merge commits were not treated as the original commit. One
  pre-existing SHA (real-rs-013) is the locked upstream anomalyco/rune
  commit, not a commit in the issue's repo; it is flagged in
  `sha_audit.json`. The other 55 remain `null` rather than guessed.
- **License undetermined: 9/105** after the audit above (20/105 at
  collection). Those 9, plus 3 restrictive/ambiguous cases, ship without
  log text, so evaluation covers 93 cases and category/language balance
  shifted slightly (e.g. flaky_test 6 → 4 evaluated, unknown 14 → 10).
- **Public CI logs were not collectable unauthenticated**: GitHub Actions
  run-log download returned HTTP 403 and code search HTTP 401 (recorded in
  `collection_log.json`). So all cases are issue-pasted logs, which biases
  toward failures someone bothered to report and toward excerpted (possibly
  trimmed by the reporter) output. `raw.githubusercontent.com` also timed
  out from this network at collection, so initial licenses came from repo
  pages; the 2026-12-28 audit read LICENSE files via the GitHub API.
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
`cases.json` is the frozen snapshot these results describe. Note that
`collect.py build` regenerates the pre-audit snapshot: it would restore
the 12 excluded log excerpts and drop the audited licenses/SHAs, so do not
commit its output without re-applying `license_audit.json`/`sha_audit.json`.
`evaluate.py` runs offline, skips the 12 log-excluded cases, and reports
the exclusion in its output and in `results.json`/`RESULTS.md`.

## Real-LLM benchmark

**Not run (no API keys).** `evaluate.py` above is offline (rules + scripted mock). To measure an actual
model on these cases, use the one-command runner in
`triage_agent/benchmark_llm.py`. It is a **dry run by default**: it prints
the selected cases and a token estimate and sends nothing.

```bash
# 1) Estimate only (no requests, no files):
python -m triage_agent.benchmark_llm --provider gemini
python -m triage_agent.benchmark_llm --provider ollama

# 2) Execute (explicit --yes; external calls also need the opt-in):
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... \
  python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --model llama3.2 --yes
```

Defaults: 20 language-stratified cases from the held-out `eval` split
(`--split dev|all`, `--max-cases` up to 105), 2,048 tokens/case and 40,960
total tokens (hard ceilings 4,096/case, 200,000 total), 60s timeout, and a
6s pause between Gemini requests (minimum 1s). Output goes to
`benchmark_real/llm_results/<provider>_<model>/results.json` + `results.csv`
(`--out-dir` to change): per-case expected/predicted category, correctness,
latency, input/output tokens and errors, plus a summary (accuracy with
errors counted wrong, latency mean/p50/p95, token totals, errors by kind).
Every row and the report are labelled `mode: real_llm` — or `mock` for
`--provider mock`, the offline scripted stand-in, whose numbers must never
be reported as LLM performance.

Cost/privacy safeguards:

- Only `gemini`, `ollama` and `mock` exist here. Gemini models must be on
  the free-tier allowlist (`gemini-2.5-flash`, `gemini-2.5-flash-lite`,
  `gemini-2.0-flash`, `gemini-2.0-flash-lite`, `gemini-1.5-flash`,
  `gemini-1.5-flash-8b`) and the endpoint is fixed; paid-only models such
  as `gemini-2.5-pro` are refused.
- Ollama must be loopback (`localhost`/`127.0.0.1`/`[::1]`, from
  `--base-url` or `OLLAMA_BASE_URL`); a remote URL needs both
  `--allow-remote-ollama` and `TRIAGE_ALLOW_EXTERNAL=1`.
- Keys are read from the environment only (`GEMINI_API_KEY` or
  `GOOGLE_API_KEY`); there is no `--api-key` flag, and keys never appear in
  output files. Logs are masked (`mask_secrets`) before sending, and the
  provider masks again.
- Retries are disabled: HTTP 429/quota or auth errors abort the run
  immediately (partial results are still written, exit code 2), as does
  exhausting the total token budget.
- **Billing caveat:** the allowlist cannot tell whether your Gemini
  project has billing enabled. With billing on, usage past the free quota
  can be charged; use a free-tier key from a project without billing and
  check the dry-run estimate first. Local Ollama and mock runs never leave
  the host and cost nothing.
