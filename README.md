<p align="center">
  <strong>English</strong> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# Test Failure Triage Agent

Turn a failing test log into a report with the failed test, source location, likely cause and next check.

[Try the live demo](https://homesweetlove.github.io/test-failure-triage-agent/play/) · [한국어](README.ko.md) · [Sample HTML report](docs/report-demo.html) · [Trace viewer](https://homesweetlove.github.io/test-failure-triage-agent/)

**Version 1.0.0.** Use read-only analysis with human review. Production use remains unverified. Marketplace and PyPI publication are pending. [Offline tests](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708519) and the [mock Action self-test](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52178708370) passed on GitHub-hosted runners. A [local model pilot](docs/ADVICE.md) exercised optional advice. [PR comment creation and updates](docs/PR_COMMENT_VERIFICATION.md) passed on GitHub. External model calls remain unverified.

## 30-second quick start

From this checkout with Python 3.10+, run the deterministic mock for free. No install, API key, network call or test execution is needed.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --provider mock
```

**Actual CLI output (abridged)** from a synthetic pytest log using the rule-based mock. No real LLM ran and no patch was tested.

```text
## Failed tests

    tests/test_calc.py::test_add

## File

    /home/runner/work/sample_repo/sample_repo/src/calc.py

## Line

    5

## Category

    type_mismatch

…

## Recommended fix

    Check the failing operation and the types supplied by its caller.

## Unified diff

    —

## Verified

    false
```

## Keep the diagnosis and add model advice

The default `direct` mode keeps the original behavior. Choose `hybrid` for advice on every failure or `selective` for low-confidence or unknown diagnoses. In both modes the parser owns the category and location, even when the model fails. This example requires a running Ollama server with the model installed.

```bash
python3 -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

The Action also accepts `mode`. Treat the JSON `advice` field as unverified. [Usage and CPU pilot](docs/ADVICE.md)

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

The Action analyzes logs only. Supply a regular file up to 2 MiB. Larger logs skip analysis and return an empty report path. It writes a job summary and temporary Markdown and JSON files. `report-format` selects `markdown`, `json` or `both` (default, Markdown primary). Save `steps.triage.outputs.report-path` before the job ends if needed. `verified` is always `false`. Passing logs yield `category=none`. The entrypoint handles analysis errors by returning zero with `category=unknown` and a potentially empty path.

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

On Linux, add `--bwrap` to `triage-agent --demo` or replace `--trusted-local` with it. Each pytest run requires bubblewrap, separate network and process namespaces and a temporary project copy. Setup failure stops verification. Use trusted code on a disposable host. See [limits](SECURITY.md).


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

Sample logs cover pytest, unittest, Jest, Vitest, cargo test and go test. Only pytest has a local verification path. [Linux CI](https://github.com/homesweetlove/test-failure-triage-agent/actions/runs/52179769864) runs small, dependency-free Rust and Go projects that intentionally fail. [These tests](tests/test_native_logs.py) check the parsed framework, test name, file and line. The agent itself does not run Rust or Go tests.

- `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`
- `dependency_error`, `import_error`, `timeout`, `configuration_error`
- `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`
- `unknown`

## Benchmarks

[Three-model CPU comparison](experiments/cpu_advice/README.md) · The parser and Qwen2.5 1.5B each classified 10/15 cases correctly. The 1.5B model produced a useful cause and check for 6/10 new Python fixtures and 0/5 previously used public logs. These are exploratory single-reviewer results.

[Paired Python checks](docs/PYTHON_CONTROLS.md) exercise 50 passing runs and 50 intentionally failing runs. These generated controls measure failure detection separately from category accuracy.

Accuracy measures how often the **rule-based classifier** matched the labeled failure category. The separate model comparison above uses different inputs. The mock uses scripted responses.

### Original real logs · 105 cases

[Historical error analysis](benchmark_real/ERROR_ANALYSIS.md) records **83.8% rule-based accuracy (88/105)** overall, with 90.6% (48/53) on dev and 76.9% (40/52) on held-out eval. The splits shared no repositories. Only dev informed rule changes. These selected GitHub issue excerpts contain no `environment_mismatch` cases or passing logs, so they cannot measure false alarms on passing runs.

### Publicly distributed subset · 93 real logs

The [2026-12-28 license audit](benchmark_real/README.md) removed 12 log excerpts while retaining metadata and labels. [Original subset results](benchmark_real/RESULTS.md) show **86.0% rule-based accuracy (80/93)**. Adding the scripted mock gave the same score. **The case mix and denominator changed, so the scores are not directly comparable.** Run `python3 benchmark_real/evaluate.py` offline to evaluate only these 93 logs.

### Public issue panel · 200 additional cases

[Field replay](benchmark_real/field/README.md) covers 200 new repositories. Rules matched **171/200 (85.5%)** provisional AI labels both before and after the parser fix. Only metadata and predictions are distributed for this panel. Replaying the earlier sets with the patch gave **81/93** and **31/35**.

[Follow-up](benchmark_real/field/README.md) · 170 → 178/199 (reused), 42 → 43/50 (new).

### Independent holdout2 · 35 real logs

[Holdout2](benchmark_real/holdout2/README.md) uses 2019–2021 issues from permissively licensed repositories, with no repository or issue URL shared with the original set. Rules evaluated without tuning on this set scored **88.6% (31/35)**. They assigned an incorrect specific category in **11.4% (4/35)** of cases (confident-wrong). The sample is small and contains zero cases of `resource_exhaustion`, `configuration_error` or `environment_mismatch`.

### Separate synthetic benchmark · 54 logs

[Full synthetic results](benchmark/RESULTS.md) cover 26 failures and one pass per split. Rules alone and rules with the scripted mock each classified **96.2% (25/26)** of failures correctly on both dev and eval. The mock verified a single sample patch, too few to estimate a general fix rate.

`python scripts/run_benchmark.py --trusted-local` executes the bundled Python sample. Omit the flag for analysis only.

### Running the real LLM benchmark

The default dry run prints an estimate and sends nothing.

```bash
python -m triage_agent.benchmark_llm --provider gemini   # or --provider ollama
TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... python -m triage_agent.benchmark_llm --provider gemini --yes
python -m triage_agent.benchmark_llm --provider ollama --yes   # local, default llama3.2
```

Execution requires `--yes`. External calls also require `TRIAGE_ALLOW_EXTERNAL=1`, and remote Ollama requires `--allow-remote-ollama` as well. The runner defaults to 20 language-stratified eval cases. Gemini models are allowlisted, but billed projects can incur charges. See [limits and output files](benchmark_real/README.md#real-llm-benchmark).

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
