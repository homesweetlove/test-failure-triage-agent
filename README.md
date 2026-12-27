# TestFailureTriageAgent

Diagnose failing pytest and Cargo test logs with a traced Python agent, then compare the failed and corrected runs in a browser using synthetic inputs and a deterministic mock model.

[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![pytest](https://img.shields.io/badge/pytest-8%2B-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Cargo logs](https://img.shields.io/badge/cargo-log%20parser-DEA584?logo=rust&logoColor=white)](examples/cargo_failure.log)
[![Sentry](https://img.shields.io/badge/Sentry-AI%20Agent%20Tracing-362D59?logo=sentry&logoColor=white)](https://docs.sentry.io/)
[![AI Agents](https://img.shields.io/badge/AI-Agents-6C5CE7)](#what-it-does)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Offline tests](https://github.com/homesweetlove/test-failure-triage-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/homesweetlove/test-failure-triage-agent/actions/workflows/tests.yml)

![test-failure-triage-agent demo](docs/demo.gif)

[Trace viewer](https://homesweetlove.github.io/test-failure-triage-agent/) · [Local viewer](demo/trace_viewer.html) · No Sentry account or model API key required for the default demo.

## What It Does

`TestFailureTriageAgent` reads a pytest or `cargo test` failure log, locates the failing source frame, proposes a one-line patch when it can, and checks that patch by running pytest on a temporary copy of the repository.

Every model call and tool call is wrapped in real `sentry-sdk` 3.x AI Agent Tracing spans (`gen_ai.invoke_agent`, `gen_ai.chat`, `gen_ai.execute_tool`). The default `--mock-llm` backend is a deterministic rule-based stand-in, so the demo runs offline and does not depend on a live model API.

The bundled example is an intentional path-handling defect:

- `--scenario buggy`: `read_source` uses the CI absolute path printed in the log (`/home/runner/work/sample_repo/sample_repo/src/calc.py`). The file is missing locally, the tool fails, and the mock retries the same call three times before returning a low-confidence diagnosis with no patch.
- `--scenario fixed`: log paths are mapped back into the local checkout. Source is read on the first try, a patch is proposed, and verification requires the original failing test to fail on a fresh baseline and pass after the patch.

Cargo logs are parsed. Verification and `run_tests` execute pytest only.

## Workflow

```mermaid
flowchart LR
    A[Failure log] --> B[Triage agent diagnosis]
    B --> C[Sentry trace correlation]
    C --> D[Browser comparison view]
    B --> E[pytest verification]
    E --> B
```

1. **Log ingestion.** `read_failure_log` and `parse_failure_log` extract failed tests, errors, and source frames from pytest or Cargo output.
2. **Triage agent diagnosis.** The agent loop calls tools, reads source, and returns a JSON diagnosis plus an optional one-line patch.
3. **Sentry trace correlation.** `sentry-sdk` records `gen_ai.*` spans. With `SENTRY_DSN` unset, a local capture transport writes JSONL and makes no network requests. With `SENTRY_DSN` set, the same envelopes are also forwarded to Sentry.
4. **Browser comparison view.** [`demo/trace_viewer.html`](demo/trace_viewer.html) and the [hosted viewer](https://homesweetlove.github.io/test-failure-triage-agent/) render the captured buggy vs fixed traces side by side.

Span tree for one run:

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

python -m triage_agent --demo
python -m pytest -q tests
python scripts/benchmark.py --runs 7
python scripts/build_viewer.py
```

`python -m pip install -r requirements.txt` installs the same runtime dependencies (`sentry-sdk` and `pytest`) without the editable package metadata.

`--demo` runs the bundled sample repo twice (`buggy`, then `fixed`) with the mock model and writes `artifacts/result_*.json`, `artifacts/spans_*.jsonl`, and `artifacts/comparison.json`. Open [`demo/trace_viewer.html`](demo/trace_viewer.html) or the [hosted viewer](https://homesweetlove.github.io/test-failure-triage-agent/) to compare the traces. `scripts/build_viewer.py` regenerates the local HTML from the files in `artifacts/`.

Single-scenario runs:

```bash
python -m triage_agent --scenario fixed
python -m triage_agent --scenario buggy
python -m triage_agent --repo ./examples/sample_repo --log ./examples/pytest_failure.log --out ./local-results
```

Exit codes: `0` when verification passes, `1` otherwise. `--demo` returns `0` only when the buggy run is unverified and the fixed run is verified. `--demo` is reserved for the bundled example.

### Custom pytest projects

```bash
python -m triage_agent --repo ./my-project --log ./pytest.log --out ./local-results
```

Install the target project's dependencies first. Use a complete pytest log with a `FAILED path::test_name` summary. The default mock only proposes a patch for the sample scalar-indexing error (`'int' object is not subscriptable`). Verification requires exactly one logged pytest failure, a matching baseline failure, an explicit pass of that same test after the patch, and a patched suite exit code of `0`.

### Sentry Cloud

```bash
export SENTRY_DSN="<your project DSN>"
export SENTRY_ENVIRONMENT=demo
python -m triage_agent --demo
```

`SENTRY_DSN` is read from the environment only. With a DSN set, spans are still copied to local JSONL.

### Optional OpenAI-compatible model

```bash
export OPENAI_API_KEY=...          # OPENAI_MODEL defaults to gpt-4o-mini
python -m triage_agent --demo --llm openai

export OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_MODEL=llama3.1
python -m triage_agent --demo --llm openai
```

The model must follow the JSON action protocol in [`triage_agent/llm.py`](triage_agent/llm.py). This backend is implemented; the checked-in demo artifacts were produced with the mock model.

## Key Capabilities

- **pytest and Cargo log parsing.** Pytest `FAILED` lines, `E   Exception` lines, and `file.py:line` frames; Cargo `test ... FAILED` lines and `panicked at file.rs:line:col` frames. See [`examples/pytest_failure.log`](examples/pytest_failure.log) and [`examples/cargo_failure.log`](examples/cargo_failure.log).
- **Deterministic mock model.** `MockLLM` (`mock-triage-rules-v1`) needs no network. Token counts are `characters / 4` estimates tagged `triage.token_source = "mock_estimate_chars_div_4"`.
- **Sentry AI Agent Tracing.** Manual spans follow the Python SDK 3.x `gen_ai.*` attributes, including `sentry_sdk.ai.set_conversation_id()`. Custom `triage.*` attributes (`triage.scenario`, `triage.retry_of_failed_call`, `triage.token_source`, `triage.verified`) are local to this project.
- **Independent pytest verification.** A proposed patch is applied on a temp copy. The original tree is left unchanged. The same test ID must fail before the patch and pass after it.
- **Buggy vs fixed comparison.** The demo isolates a path-normalisation defect that shows up as repeated `read_source` `FileNotFound` tool errors in the buggy trace.
- **Offline tests.** `python -m pytest -q tests` covers parsing, path confinement, verification, the retry loop, CLI exit codes, and captured `gen_ai.*` spans. CI runs the same suite on Python 3.10 and 3.12.

Current v0.2 spans record message lengths and selected tool metadata. Source bodies, failure logs, and patch text stay out of the tool-span payload. Diagnosis JSON written to `--out` can still contain source and logs.

Checked-in files under [`artifacts/`](artifacts/) and the hosted viewer are earlier synthetic captures. Re-run `--demo` locally for current span payloads and timings.

## Project Layout

```text
triage_agent/           CLI, agent loop, tools, mock/OpenAI backends, Sentry tracing
examples/               Synthetic pytest log, Cargo log, and sample_repo
artifacts/              Checked-in demo results, span JSONL, and benchmark medians
demo/trace_viewer.html  Local buggy vs fixed comparison UI
docs/index.html         GitHub Pages copy of the viewer
scripts/benchmark.py    Repeated local runs and median report
scripts/build_viewer.py Rebuilds demo/trace_viewer.html from artifacts/
tests/                  Offline pytest suite
```

| Path | Role |
|---|---|
| [`triage_agent/cli.py`](triage_agent/cli.py) | `python -m triage_agent` flags and exit codes |
| [`triage_agent/agent.py`](triage_agent/agent.py) | Agent loop and `gen_ai.*` / `verify_fix` spans |
| [`triage_agent/tools.py`](triage_agent/tools.py) | Log parsing, path mapping, pytest verification |
| [`triage_agent/llm.py`](triage_agent/llm.py) | Mock rules and OpenAI-compatible client |
| [`triage_agent/tracing.py`](triage_agent/tracing.py) | `sentry-sdk` init and local capture transport |
| [`examples/sample_repo`](examples/sample_repo) | Tiny pytest project with a scalar-index bug |

## Safety

Run only trusted code and trusted model output in a disposable environment. pytest executes repository code with the current user's permissions. A temporary copy is not a sandbox. Keep credentials out of the environment, and do not point this at an unreviewed checkout that has secrets.

## Limitations

- The mock patch heuristic handles the sample `"not subscriptable"` pattern and otherwise proposes nothing.
- `run_tests` and verification support pytest projects only.
- Multiple logged failures are not auto-verified.
- Passing tests do not prove semantic correctness. Custom pytest reporters can prevent verification.
- Mock token counts are estimates. Cost is not computed locally.

## Contributing

Use Python 3.10+ and `python -m pip install -e ".[dev]"`. Unset `SENTRY_DSN` for offline tests. Add a synthetic regression case for parsing or verification changes. Run `python -m pytest -q tests` before opening a pull request. Do not commit real logs, credentials, or traces from private repositories.

## License

[Apache License 2.0](LICENSE)
