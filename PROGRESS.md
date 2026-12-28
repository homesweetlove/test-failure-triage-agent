# PROGRESS

Current package **0.4.0** (unreleased) on `feature/production-readiness`.
See the [benchmarks](README.md#benchmarks) for rule-based and scripted mock results.
The real LLM benchmark was not run (no API keys).

## Historical phases 1–8

Versions, test counts and environment details below refer to the original branch.

- 2026-12-28: cloned, branch `feature/llm-github-actions` from main 488cfb6. Baseline: 40 passed in 7.75s.
- Toolchains: python3.12, node present; cargo/go absent -> Rust/Go support is log-parsing only, execution unverified.
- No LLM API keys in env; real-provider live calls unverified by design (contract tests with fake transports).

- [x] Phase 1 added six providers and offline contract tests. No API keys were used. Live LLM calls remain unverified. External requests require `allow_external=True` or `TRIAGE_ALLOW_EXTERNAL=1`, including remote URLs configured for local adapters.
- [x] Phase 2 added six log parsers, rule-based analysis, JSON and Markdown reports, and the read-only `analyze` command. Passing logs yield JSON `null`. A suggested diff is unverified. Framework coverage uses sample logs.
- The full suite passed 103 tests, including the original 40. The mock CLI also ran with site packages disabled.
- Provider budgets use estimated prompt tokens before sending and reported usage afterward. Set `prices=(input_usd_per_million, output_usd_per_million)` with `max_cost` for external requests. A post-response check cannot prevent charges already incurred.

- [x] Phase 3 added explicit trusted-local pytest execution, bounded patch attempts, guardrails, temporary copies, a focused rerun and full regression comparison. The bundled demo opts into trusted execution. Binary detection is informational. The verifier provides no security sandbox or network isolation.
- [x] Phase 4 added the read-only composite action, an example workflow and a local-action self-test using the existing synthetic pytest log. The existing tests workflow already used read-only contents permission and full commit pins.
- Local validation passed all 131 tests with `.venv/bin/python -m pytest -q`. The trusted sample verified in one attempt and the default run remained analysis-only. The isolated entrypoint wrote both reports, summary and outputs for the sample. Comment deduplication and fork handling used a fake runner.
- System PyYAML parsed the action, both workflows and the usage example. External action pins were checked for 40-character SHA format only. The real GitHub Actions run is pending push. Live PR commenting and paid providers remain untested.

- [x] Phase 5 added 54 synthetic cases and [benchmark results](benchmark/RESULTS.md). Both splits contain 26 failures and one pass. Eval category accuracy was 2/26 for the parser-disabled approximation and 25/26 for rules and the mock provider. Both scored 23/25 each for file, line and diagnostic keyword. Neither flagged either passing log. The single MockLLM patch passed focused and regression pytest checks. D and E were not run because no API key was supplied. Separate hosted tests now generate real Go and Rust failure logs.
- [x] Phase 6 added `analyze --format html` and a [synthetic report](docs/report-demo.html). Only independent verification can enable the verified badge. The CLI stays read-only. The original trace viewer is unchanged.
- Rebuild with `.venv/bin/python scripts/run_benchmark.py --trusted-local` followed by `.venv/bin/python scripts/build_report_demo.py --trusted-local`. Both commands opt into running pytest on the bundled sample. Wall-clock measurements vary.
- Local checks passed all 138 tests with `.venv/bin/python -m pytest -q`. The analysis-only benchmark and HTML CLI ran with site packages disabled. Theme toggle logic passed a Node smoke test with a simulated DOM. Browser layout was not visually tested.

- [x] Phase 7 rewrote [README.md](README.md) and [README.ko.md](README.ko.md), added contribution and security guidance, an Unreleased changelog, issue and PR templates, ten starter candidates and preparation checklists for Marketplace and PyPI.
- Updated package metadata and runtime version to 0.3.0 and registered `triage-agent`. Built the source distribution and wheel with `.venv/bin/python -m build`. Installed the wheel without dependencies in a fresh virtual environment and confirmed the mock console command reported `type_mismatch` at line 5. Refreshed the local editable install.
- Local validation passed all 138 tests with `.venv/bin/python -m pytest -q`. The offline demo reproduced three buggy retries and a verified fixed run. Checked local Markdown links, parsed the two issue forms and both workflow snippets as YAML, and matched both README benchmark tables to the recorded scores.
- At this stage hosted CI and live integrations were still pending. No v1 tag or release exists. Marketplace and PyPI publication remain pending.
- Phase 8 local verification: 138 passed, compileall ok, wheel+sdist build ok, secret scan clean (only redaction regex), YAML parsed, HTML demo screenshot checked.
- Push attempted 2026-12-28: plain git push has no credentials; GitHub connector create_branch returned 403 "Resource not accessible by integration" (repo likely not selected for the Muse GitHub App). The branch was local-only at that point. No hosted self-test was verified during this phase.

## Public data review (0.4.0)

[Hosted CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) passed the [mock Action self-test](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769882) and 234 tests on each of Python 3.10 and 3.12, including parsing failures generated by Go and Rust fixtures. The [comment integration check](docs/PR_COMMENT_VERIFICATION.md) passed with synthetic logs. External model calls remain unverified.
