# TestFailureTriageAgent

Analyze a failing test log into a structured report, then optionally run the traced agent that proposes a pytest fix and records Sentry spans.

[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![pytest](https://img.shields.io/badge/pytest-8%2B-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Cargo logs](https://img.shields.io/badge/cargo-log%20parser-DEA584?logo=rust&logoColor=white)](examples/cargo_failure.log)
[![Sentry](https://img.shields.io/badge/Sentry-AI%20Agent%20Tracing-362D59?logo=sentry&logoColor=white)](https://docs.sentry.io/)
[![AI Agents](https://img.shields.io/badge/AI-Agents-6C5CE7)](#what-it-does)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Offline tests](https://github.com/homesweetlove/test-failure-triage-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/homesweetlove/test-failure-triage-agent/actions/workflows/tests.yml)

![test-failure-triage-agent demo](docs/demo.gif)

[한국어](README.ko.md) · [Sample HTML report](docs/report-demo.html) · [Trace viewer](https://homesweetlove.github.io/test-failure-triage-agent/) · [Local viewer](demo/trace_viewer.html)

Package version `0.5.0` is unreleased alpha. The Action and wheel are not published to Marketplace or PyPI. The GIF above is a traced `--demo` capture against [`examples/pytest_failure.log`](examples/pytest_failure.log).

## What It Does

`analyze` reads one log and writes a Markdown, JSON, or HTML report. It detects pytest, unittest, Jest, Vitest, `cargo test`, and `go test` output, then extracts failed tests, file, line, and a rule-based category. The default `mock` provider stays offline. Optional `--mode hybrid` or `--mode selective` can add model advice; the parser still owns the category and location.

The traced agent is a separate path. It reads the log, opens the failing source frame, proposes a one-line Python patch, and verifies that patch with pytest only when `--trusted-local` or `--demo` is set. Every model call and tool call is wrapped in `sentry-sdk` 3.x spans (`gen_ai.invoke_agent`, `gen_ai.chat`, `gen_ai.execute_tool`).

The bundled agent demo still uses an intentional path-handling defect:

- `--scenario buggy`: `read_source` uses the CI absolute path printed in the log. The file is missing locally, the tool fails, and the mock retries the same call three times.
- `--scenario fixed`: log paths are mapped back into the local checkout. With trusted local execution, the sample scalar-index bug can be patched and verified.

Only pytest has a local verification path. Other frameworks are parsed, not executed.

## Workflow

```mermaid
flowchart LR
    A[Failure log] --> B[Read-only analyze]
    B --> C[Markdown / JSON / HTML report]
    A --> D[Traced agent diagnosis]
    D --> E[Sentry trace correlation]
    E --> F[Browser comparison view]
    D --> G{Trusted local pytest?}
    G -->|Yes| H[Temporary copy verification]
    G -->|No| I[Analysis only]
```

1. **Log ingestion.** `analyze` and the agent both start from a log file. Parsers extract framework, failed tests, and source frames.
2. **Diagnosis.** Read-only analysis returns a category and recommended check. The agent loop can also read source and propose a patch.
3. **Sentry trace correlation.** Agent runs record `gen_ai.*` spans. With `SENTRY_DSN` unset, a local capture transport writes JSONL. With `SENTRY_DSN` set, envelopes are also forwarded to Sentry.
4. **Browser comparison view.** [`demo/trace_viewer.html`](demo/trace_viewer.html) and the [hosted viewer](https://homesweetlove.github.io/test-failure-triage-agent/) render historical buggy vs fixed traces.

Span tree for one agent run:

```text
triage.run
└── invoke_agent TestFailureTriageAgent    op=gen_ai.invoke_agent
    ├── chat <model>                      op=gen_ai.chat
    ├── execute_tool <tool>               op=gen_ai.execute_tool
    └── verify_fix                        op=triage.verify
```

## Quickstart

Python 3.10+ is required. From a source checkout:

```bash
git clone https://github.com/homesweetlove/test-failure-triage-agent.git
cd test-failure-triage-agent
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"

python -m triage_agent analyze --log examples/pytest_failure.log --provider mock
python -m pytest -q tests
```

`analyze` prints Markdown by default. A generated report exits `0`, including when the log contains a failed test. Handled input or provider errors return `1`. `--format json` and `--format html --out report.html` are also supported. A recognized passing log produces JSON `null`.

On the sample pytest log, the mock report includes `tests/test_calc.py::test_add`, line `5`, category `type_mismatch`, and `Verified: false`.

### Optional model advice

```bash
python -m triage_agent analyze --log examples/pytest_failure.log --mode hybrid --provider ollama --model llama3.2
```

`direct` keeps the original provider behavior. `hybrid` asks for advice on each failing log. `selective` asks only for low-confidence or unknown diagnoses. Advice does not change the parser category or mark a fix verified. See [`docs/ADVICE.md`](docs/ADVICE.md).

### Traced agent

Without `--trusted-local`, an agent run stays analysis-only and prints that pytest was not executed.

```bash
unset SENTRY_DSN
python -m triage_agent --repo ./examples/sample_repo --log ./examples/pytest_failure.log --out ./local-results
python -m triage_agent --repo ./examples/sample_repo --log ./examples/pytest_failure.log --out ./local-results --trusted-local
python -m triage_agent --demo --out ./local-results
```

`--demo` runs the bundled sample twice and enables unsandboxed pytest. It returns `0` only when the buggy run is unverified and the fixed run is verified. `--demo` is reserved for the bundled example. `--max-fix-attempts` defaults to `3`.

A single trusted run returns `0` for a verified fix and `1` otherwise. Verification requires one logged pytest failure, a fresh baseline that reproduces it, an explicit pass of that test after the patch, and a full-suite pass that keeps previously passing tests.

### GitHub Action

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

Pin a reviewed commit SHA before use. The Action analyzes logs only, accepts a regular file up to 2 MiB, and always sets `verified` to `false`. Optional `pr-comment: 'true'` updates one same-repository PR comment and skips forks. See [`examples/github-actions/usage.yml`](examples/github-actions/usage.yml) and [`docs/PR_COMMENT_VERIFICATION.md`](docs/PR_COMMENT_VERIFICATION.md).

## Providers

Use `--provider` and optional `--model` with `analyze`, or the Action inputs of the same names.

| Provider | Environment | External opt-in |
|---|---|---|
| `mock` | None | Offline rules |
| `openai` | `OPENAI_API_KEY` | Required |
| `anthropic` | `ANTHROPIC_API_KEY` | Required |
| `gemini` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Required |
| `ollama` | `OLLAMA_BASE_URL` (default `http://localhost:11434`) | Outside loopback |
| `openai-compatible` | `LLM_BASE_URL` (default `http://localhost:8080/v1`), optional `LLM_API_KEY` | Outside loopback |

Set `TRIAGE_ALLOW_EXTERNAL=1` only after reviewing what may leave the host. Loopback hosts are `localhost`, `127.0.0.1`, and `[::1]`. The traced agent separately accepts `--llm mock` or `--llm openai`.

## Key Capabilities

- **Multi-framework parsers.** Pytest, unittest, Jest, Vitest, cargo test, and go test. Categories include `assertion_failure`, `type_mismatch`, `null_reference`, `index_error`, `dependency_error`, `import_error`, `timeout`, `configuration_error`, `resource_exhaustion`, `flaky_test`, `compilation_error`, `environment_mismatch`, and `unknown`.
- **Read-only reports.** Markdown, JSON, and standalone HTML. Analysis never marks a patch verified.
- **Optional advice.** Hybrid and selective modes keep parser findings and attach unverified model advice.
- **Sentry AI Agent Tracing.** Manual `gen_ai.*` spans, plus local `triage.*` attributes such as `triage.scenario`, `triage.retry_of_failed_call`, `triage.token_source`, and `triage.verified`.
- **Trusted pytest verification.** Patches apply on a temporary copy. The original tree stays unchanged.
- **Offline tests.** `python -m pytest -q tests` covers parsers, providers, advice, the Action entrypoint, verification, and captured spans. CI runs that suite on Python 3.10 and 3.12.

## Benchmarks

These figures come from the checked-in result files. The mock is a scripted stand-in, not a live model. External model classification was not evaluated.

| Set | What it measures | Result |
|---|---|---|
| [Public real logs](benchmark_real/RESULTS.md) | Rule-based category accuracy on 93 retained excerpts | 86.0% (80/93) |
| [Holdout2](benchmark_real/holdout2/README.md) | Untuned rules on 35 independent logs | 88.6% (31/35); confident-wrong 11.4% (4/35) |
| [Original 105 logs](benchmark_real/ERROR_ANALYSIS.md) | Historical run before the license audit | 83.8% (88/105) |
| [Synthetic benchmark](benchmark/RESULTS.md) | Rules on 26 failures per split | 96.2% (25/26) on eval and dev |
| [Python controls](docs/PYTHON_CONTROLS.md) | 50 passing and 50 failing generated runs | 0/50 false positives and 0/50 false negatives after the parser change |

The public subset dropped 12 excerpts in the 2026-12-28 license audit, so 80/93 is not directly comparable to 88/105. Holdout2 has no `resource_exhaustion`, `configuration_error`, or `environment_mismatch` cases.

```bash
python3 benchmark_real/evaluate.py
python scripts/run_benchmark.py --trusted-local
python scripts/check_controls.py --out local-results.json
python -m triage_agent.benchmark_llm --provider gemini
```

`benchmark_llm` is a dry run until `--yes`. External calls also need `TRIAGE_ALLOW_EXTERNAL=1`.

## Project Layout

```text
triage_agent/              CLI, parsers, providers, advice, agent, verification, tracing
examples/                  Synthetic pytest and cargo logs, sample_repo, Action usage
benchmark/                 Synthetic 54-log benchmark
benchmark_real/            Real-log benchmark, public subset, and holdout2
action.yml                 Composite GitHub Action
docs/demo.gif              Traced demo capture
docs/report-demo.html      Sample HTML report
demo/trace_viewer.html     Historical buggy vs fixed trace viewer
tests/                     Offline pytest suite
```

| Path | Role |
|---|---|
| [`triage_agent/cli.py`](triage_agent/cli.py) | `analyze` and traced-agent flags |
| [`triage_agent/parsers.py`](triage_agent/parsers.py) | Framework detection and categories |
| [`triage_agent/providers.py`](triage_agent/providers.py) | Mock and model adapters |
| [`triage_agent/advice.py`](triage_agent/advice.py) | `direct`, `hybrid`, and `selective` modes |
| [`triage_agent/agent.py`](triage_agent/agent.py) | Agent loop and `gen_ai.*` spans |
| [`triage_agent/verification.py`](triage_agent/verification.py) | Trusted-local pytest verification |
| [`scripts/action_entrypoint.py`](scripts/action_entrypoint.py) | Action report and optional PR comment |

## Safety

Read-only `analyze` does not execute repository code. `--trusted-local` and `--demo` run pytest with the current user's permissions. A temporary copy is not a sandbox. Keep credentials out of the environment. Treat logs, model output, and suggested diffs as untrusted. See [`SECURITY.md`](SECURITY.md).

## Limitations

- Analysis reports stay unverified. Only the trusted pytest path can mark a fix verified.
- Custom reporters, truncated logs, and multiple failures can prevent verification.
- The mock patch heuristic targets the sample scalar-index error.
- Passing tests do not prove semantic correctness.
- Mock token counts are character-length estimates.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Use Python 3.10+ and `python -m pip install -e ".[dev]"`. Unset `SENTRY_DSN` and `TRIAGE_ALLOW_EXTERNAL` for offline tests. Run `python -m pytest -q tests` before opening a pull request.

## License

[Apache License 2.0](LICENSE)
