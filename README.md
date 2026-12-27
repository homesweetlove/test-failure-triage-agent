# Test Failure Triage Agent

Turn a failing test log into a report with the failed test, source location, likely cause and next check.

[한국어](README.ko.md) · [Sample HTML report](docs/report-demo.html) · [Trace viewer](https://homesweetlove.github.io/test-failure-triage-agent/)

**Production readiness — alpha (0.4.0, unreleased).** Use read-only analysis with human review while evaluating the tool. Production use remains unverified. There is no v1 tag and v1.0.0 has not been released. The Action and Python package have not been published to Marketplace or PyPI. Live LLM calls, Rust and Go execution, hosted Actions runs and live PR comments remain unverified.

## 30-second quick start

From this checkout with Python 3.10+, run the deterministic mock for free. No install, API key, network call or test execution is needed.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

Look for `tests/test_calc.py::test_add`, `src/calc.py` line 5 and `type_mismatch`. The sample indexes an integer. The report says `verified: false` because no patch was tested.

## GitHub Actions

Add these steps after checkout and dependency installation in a job with `permissions: {contents: read}`. Explicit Bash enables pipeline failure detection so `tee` preserves the log and pytest can still fail the job.

```yaml
- name: Run tests
  id: tests
  shell: bash
  run: python -m pytest -q 2>&1 | tee pytest.log
- name: Explain failure
  if: failure() && steps.tests.outcome == 'failure'
  id: triage
  uses: homesweetlove/test-failure-triage-agent@main
  with:
    test-log: pytest.log
    provider: mock
    report-format: both
```

**Pin a reviewed full commit SHA** containing [action.yml](action.yml) before use. `@main` is a moving placeholder. See the [full workflow](examples/github-actions/usage.yml).

The Action analyzes logs only. It writes a job summary and temporary Markdown and JSON files. `report-format` selects `markdown`, `json` or `both` (default, Markdown primary). Save `steps.triage.outputs.report-path` before the job ends if needed. `verified` is always `false`. Passing logs yield `category=none`. The entrypoint handles analysis errors by returning zero with `category=unknown` and a potentially empty path.

The default `timeout-minutes` is 5. Without interval timers only provider requests are bounded. For external `max-cost-usd`, set `TRIAGE_PRICES_USD_PER_MILLION` to comma-separated input and output USD rates per million tokens. Estimates and checks after a response cannot guarantee a spending cap.

## CLI

Install from source in a virtual environment for the console command and traced agent. `python -m triage_agent` accepts the same arguments.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
triage-agent analyze --log examples/pytest_failure.log --format json
triage-agent analyze --log examples/pytest_failure.log --format html --out report.html
```

`analyze` prints Markdown by default. A recognized passing log produces JSON `null`. Exit 0 means the report was generated, including for a failed test. Handled input or provider errors return 1.

For the traced agent, install the target project's dependencies and pass a complete pytest log and a writable output directory. The first command leaves execution disabled. The second **runs trusted code and proposed changes without a sandbox**. Use a disposable, isolated host with no credentials.

```bash
unset SENTRY_DSN
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results
triage-agent --repo ./my-project --log ./pytest.log --out ./local-results --trusted-local --max-fix-attempts 3
```

Inspect `result_fixed.json` and `spans_fixed.jsonl`. A single agent run returns 0 for a verified fix and 1 otherwise, including analysis only. Verification requires one failing pytest ID in the summary, a fresh baseline reproducing it, explicit focused and full-suite passes for that test, and a successful full run retaining prior passes. Changes stay in temporary copies.

## Providers

Use `--provider` and optional `--model` with `analyze`, or the Action's `provider` and `model` inputs. Only the mock was exercised end to end. Other adapters were tested with simulated responses.

| Provider | Environment | External opt-in |
|---|---|---|
| `mock` | None | Offline rules |
| `openai` | `OPENAI_API_KEY` | Required |
| `anthropic` | `ANTHROPIC_API_KEY` | Required |
| `gemini` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Required |
| `ollama` | `OLLAMA_BASE_URL` (default `http://localhost:11434`) | Outside loopback |
| `openai-compatible` | `LLM_BASE_URL` (default `http://localhost:8080/v1`), optional `LLM_API_KEY` | Outside loopback |

Set `TRIAGE_ALLOW_EXTERNAL=1` only after reviewing what may leave the host. The local exceptions are `localhost`, `127.0.0.1` and `[::1]`. The traced agent separately accepts `--llm mock` or `--llm openai` with `OPENAI_BASE_URL`, `OPENAI_MODEL` and `OPENAI_API_KEY`. Remote requests still require opt-in.

## Log formats and categories

Sample logs cover pytest, unittest, Jest, Vitest, cargo test and go test. Only pytest has a local verification path. Rust and Go execution is unverified.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## Synthetic benchmark

[Full results and definitions](benchmark/RESULTS.md) cover 54 synthetic logs. Each split has 26 failures and one pass. Scores show accuracy and the number of annotated cases. **Mock means deterministic rules, not real AI.**

| Split | Method | Category | File | Line | First test | Keyword |
|---|---|---:|---:|---:|---:|---:|
| Eval | A · Parsers disabled | 7.7% (26) | 0.0% (25) | 0.0% (25) | 0.0% (24) | 0.0% (25) |
| Eval | B · Rules | 96.2% (26) | 92.0% (25) | 92.0% (25) | 95.8% (24) | 92.0% (25) |
| Eval | C · Rules + mock | 96.2% (26) | 92.0% (25) | 92.0% (25) | 95.8% (24) | 92.0% (25) |
| Dev | A · Parsers disabled | 3.8% (26) | 0.0% (25) | 0.0% (25) | 0.0% (23) | 0.0% (25) |
| Dev | B · Rules | 96.2% (26) | 96.0% (25) | 96.0% (25) | 100.0% (23) | 96.0% (25) |
| Dev | C · Rules + mock | 96.2% (26) | 96.0% (25) | 96.0% (25) | 100.0% (23) | 96.0% (25) |

A approximates a baseline that always returns unknown. C adds a scripted tool loop where source exists. Its **one** eval patch passed focused and regression checks. No method flagged either passing log. Keyword overlap cannot establish causality. D (real LLM) and E (real LLM with verification) were `not_run`.

Reproduce with `python scripts/run_benchmark.py --trusted-local` in the source checkout. This runs the bundled Python sample. Omit the flag for analysis only.

## Real-world benchmark

The [dataset](benchmark_real/README.md) contains 105 failure logs excerpted from public issues across 95 open-source repositories. Each repository appears in only one split. Only dev examples informed the rule changes.

| Split | Correct classifications | Category accuracy |
|---|---:|---:|
| Dev | 48/53 | 90.6% |
| Held-out eval | 40/52 | 76.9% |
| Overall | 88/105 | 83.8% |

[Full results](benchmark_real/RESULTS.md) show identical accuracy for rules and the scripted mock. No live LLM was verified. The sample has **0** `environment_mismatch` cases and no passing logs, so it cannot measure false alarms on passing runs. Issue reports are selectively sampled and may contain multiple failures.

Run `python3 benchmark_real/evaluate.py` offline to reproduce the scores.

### Real-LLM benchmark (Gemini free tier / local Ollama)

One command, dry run by default (estimate only, nothing sent):

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

Safeguards: only free-tier Gemini models (allowlist, e.g. `gemini-2.5-flash`) and loopback Ollama are accepted — paid providers/models and remote Ollama URLs are refused; execution needs `--yes` plus `TRIAGE_ALLOW_EXTERNAL=1` for external calls; keys come from the environment only; logs are masked before sending; defaults cap the run at 20 language-stratified eval cases, 2,048 tokens/case and 40,960 total, with a 6s delay between Gemini requests and immediate abort (no retries) on HTTP 429/quota. Results (accuracy, latency, tokens, errors; labelled `real_llm` vs `mock`) land in `benchmark_real/llm_results/<provider>_<model>/results.json` + `results.csv`. Use a Gemini key from a project **without billing** — a billed project can be charged beyond free quota. See [benchmark_real/README.md](benchmark_real/README.md#real-llm-benchmark).

## Architecture

```mermaid
flowchart LR
    Log[Log] --> CLI[analyze / Action]
    CLI --> P{Provider}
    P --> M[Mock rules and parsers]
    P --> L[Model adapter]
    M --> R[Read-only report]
    L --> R
    Log --> A[Traced agent]
    A --> T[Log and source tools]
    A --> B[MockLLM or OpenAI-compatible]
    A --> V{Trusted local execution?}
    V -->|Yes| X[Temporary copies and pytest]
    V -->|No| Y[Analysis only]
    A --> S[Local Sentry spans]
    S -->|SENTRY_DSN| C[Sentry project]
```

## Security model

- Keep `contents: read` and disable persisted checkout credentials. Never expose secrets or write tokens to fork PRs. Optional `pr-comment: 'true'` requires `pull-requests: write` and GitHub CLI. It targets one updatable comment on same-repository PRs and skips forks.
- Treat logs, model output and suggested diffs as untrusted. Never execute embedded instructions. Masking is best effort. Review reports, summaries, traces and artifacts before sharing. External models may receive logs and prompts, plus selected source in agent mode.
- `--trusted-local` and `--demo` permit unsandboxed pytest. Temporary copies, patch checks, an environment allowlist and disabled pytest plugin autoload do not isolate the filesystem or network. Sandbox binary detection is informational. See [Security](SECURITY.md).

## Limitations

Custom reporters, truncated logs and multiple failures can prevent verification. The mock fix targets the sample scalar indexing error. Patch guards reject test edits and may also reject valid source edits. Passing tests cannot prove semantic correctness. The wheel requires explicit project and log paths for agent runs. Use the checkout for the demo.

## Choosing a tool

| Tool category | Typical focus | This project's scope |
|---|---|---|
| CI log summarizers | Condense broad build output | Extract test IDs, locations and evidence from one log |
| Flaky-test detectors | Compare repeated outcomes across runs | Flag clues in one log without estimating flake frequency |
| SWE agents | Explore and change a repository across tasks | Check bounded line replacements in disposable pytest copies |

## Sentry AI Agent Tracing

From an editable checkout, compare the intentional path bug with the corrected agent. This demo **executes the bundled sample** and expects the buggy run to remain unverified and the fixed run to verify.

```bash
unset SENTRY_DSN
triage-agent --demo --out ./local-results
```

The buggy agent retries the same missing CI path three times. The fixed agent maps the longest existing suffix inside the repository. Compare `spans_buggy.jsonl` and `spans_fixed.jsonl` by conversation ID (`triage-buggy`, `triage-fixed`).

```text
triage.run
└── gen_ai.invoke_agent
    ├── gen_ai.chat
    ├── gen_ai.execute_tool
    └── triage.verify
```

The SDK captures spans locally. Setting `SENTRY_DSN` also forwards envelopes to Sentry independently of model opt-in. Set `SENTRY_ENVIRONMENT` to distinguish runs. Inspect `error.type`, `triage.retry_of_failed_call`, `triage.verified` and `triage.token_source`. Mock token counts estimate characters divided by four.

The [historical viewer](https://homesweetlove.github.io/test-failure-triage-agent/) uses synthetic v0.1 captures with full messages and seven-run medians. These predate the current verifier. Two historical Sentry Cloud traces used SDK 3.1.0, environment `demo-clean` and a mock model.

| Run | Trace ID | Chat calls | Tool calls | Tool errors |
|---|---|---:|---:|---:|
| buggy | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 |
| fixed | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 |

## Contributing

[Contributing guide](CONTRIBUTING.md) · [First issues](docs/GOOD_FIRST_ISSUES.md) · [Changelog](CHANGELOG.md) · [Marketplace checklist](docs/MARKETPLACE.md) · [PyPI checklist](docs/PYPI.md)

## License

[Apache-2.0](LICENSE)
