# TestFailureTriageAgent — debugging an agent defect with Sentry AI Agent Tracing

[Compare the failed and corrected runs in the trace viewer](https://homesweetlove.github.io/test-failure-triage-agent/) · Synthetic logs and a deterministic mock model. No account or API key required.

A small Python agent that triages a failing **pytest** (or **cargo test**) run:
it reads the failure log, finds the failing source frame, reads that source,
proposes a minimal one-line fix, and then **verifies the fix by actually running
the test suite** on a patched copy of the repository.

Every model call and tool call is wrapped in **real `sentry-sdk` AI Agent
Tracing spans** (`gen_ai.invoke_agent` → `gen_ai.chat` / `gen_ai.execute_tool`),
following Sentry's manual-instrumentation spec for Python SDK 3.x.

The repository contains a reproducible **intentional defect** so the traces
have something real to show:

* `--scenario buggy`: `read_source` uses the file path exactly as printed in the
  CI log (`/home/runner/work/sample_repo/sample_repo/src/calc.py`). That path does
  not exist on the local checkout, so the tool fails and the agent retries the
  same call 3 times before giving up with a low-confidence answer and no fix.
* `--scenario fixed`: paths from logs are mapped back into the local repository
  (longest existing suffix, confined to the repo root). The source is read on the
  first try, a fix is proposed, and verification passes.

## Using v0.2

Run only on **trusted code and trusted model output** in an isolated, disposable environment.
pytest executes repository code and proposed changes with the current user's permissions.
A temporary copy protects the original files from normal patch writes, but it is not a sandbox.
Keep credentials out of the environment. Never run this on an unreviewed pull request with secrets.

```bash
python -m triage_agent --repo ./my-project --log ./pytest.log --out ./local-results
```

Install the target project's dependencies first. Use a complete pytest log with a
`FAILED path::test_name` summary. The default mock only recognizes the sample scalar
indexing error. With a proposed patch, verification requires the same test ID to fail
in a fresh baseline, pass explicitly after patching, and the patched suite to exit 0.
Multiple reported failures are not auto-verified. Skips, missing tests and timeouts
do not establish a fix. Results are written to `result_fixed.json` by default.

Single runs return 0 for a verified change and 1 for an unverified outcome.
`--demo` expects an unverified buggy run and a verified fixed run. Use it from a source checkout.
The fixed loop stops consecutive identical failed calls. The buggy example retains its retry loop.

The agent records message lengths and selected tool metadata in its manual spans.
Diagnosis JSON can contain source and logs. Keep outputs private and inspect them before sharing.
An external model receives prompts, logs and selected source. Setting SENTRY_DSN enables
trace forwarding. The public [viewer](https://homesweetlove.github.io/test-failure-triage-agent/)
and checked-in artifacts are historical v0.1 captures with synthetic data and full messages.
The measurements below predate the new verification checks. Re-run locally for current results.

## Original demo and measurement notes

* **Model backend.** The default `--mock-llm` backend is a deterministic,
  rule-based *stand-in* for a model, not an LLM. Its token counts are an
  estimate (characters / 4) and every chat span is tagged
  `triage.token_source = "mock_estimate_chars_div_4"`. A real
  OpenAI-compatible backend (`--llm openai`, works with OpenAI or local Ollama)
  records the provider's `usage` values instead. **No real-LLM run has been
  performed yet.**
* **Sentry destination.** When `SENTRY_DSN` is set, real `sentry-sdk 3.1.0`
  spans are sent to Sentry Cloud (verified in project
  `test-failure-triage-agent`, environment `demo-clean`: buggy trace
  `179e5677c7fe43f6a188af9c1c8d3767`, fixed trace
  `a84fba3b1a724e0bb5a70b57e84cf33a`). If `SENTRY_DSN` is unset, the SDK still
  creates the spans, and a local capture transport records them to JSONL without
  making network requests. The interactive HTML viewer at
  [homesweetlove.github.io/test-failure-triage-agent](https://homesweetlove.github.io/test-failure-triage-agent/)
  renders those local JSONL captures alongside the 7-run median benchmark.
* **Inputs are synthetic.** `examples/sample_repo` is a tiny made-up project. The
  pytest log was produced by a real local pytest run, with only the source-frame
  path rewritten to a CI-style absolute path. `examples/cargo_failure.log` is a
  hand-written example of cargo output used to test the parser.
* Historical benchmark numbers come from local runs (see
  `artifacts/`).

## Architecture

```mermaid
flowchart TD
    CLI["CLI: python -m triage_agent<br/>--scenario buggy|fixed --demo"] --> AG["TriageAgent loop<br/>span: invoke_agent TestFailureTriageAgent"]
    AG -->|"span: chat &lt;model&gt;"| LLM{"Model backend"}
    LLM -->|default| MOCK["MockLLM<br/>deterministic rules, offline"]
    LLM -->|--llm openai| OAI["OpenAI-compatible API<br/>OpenAI / Ollama"]
    AG -->|"span: execute_tool &lt;tool&gt;"| TB["Toolbox"]
    TB --> T1[read_failure_log]
    TB --> T2[parse_failure_log]
    TB --> T3["read_source<br/>buggy vs fixed path normalisation"]
    TB --> T4["run_tests<br/>pytest on temp copy"]
    AG -->|"span: verify_fix"| V["Deterministic verification<br/>apply patch, run pytest"]
    AG --> SDK[sentry-sdk 3.x]
    SDK -->|SENTRY_DSN set| SC[Sentry Cloud]
    SDK -->|always| CAP["CaptureTransport<br/>artifacts/spans_*.jsonl"]
    CAP --> VIEW[demo/trace_viewer.html]
```

Span tree for one run:

```text
triage.run                                   (segment)
└── invoke_agent TestFailureTriageAgent      op=gen_ai.invoke_agent
    ├── chat <model>                         op=gen_ai.chat          (usage tokens)
    ├── execute_tool read_failure_log        op=gen_ai.execute_tool
    ├── chat <model>
    ├── execute_tool parse_failure_log
    ├── ...
    └── verify_fix                           op=triage.verify
```

Attributes follow the Sentry docs: `gen_ai.operation.name`, `gen_ai.agent.name`,
`gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.provider.name`,
`gen_ai.input.messages` / `gen_ai.output.messages` (JSON strings in the
`{role, parts}` format), `gen_ai.usage.input_tokens`,
`gen_ai.usage.output_tokens`, `gen_ai.tool.name`, `gen_ai.tool.call.arguments`,
`gen_ai.tool.call.result`; failed tools set span status and `error.type`.
Each run sets a conversation id via `sentry_sdk.ai.set_conversation_id()`, which
appears as `gen_ai.conversation.id` (for the Conversations view).
Custom `triage.*` attributes (`triage.scenario`, `triage.retry_of_failed_call`,
`triage.token_source`, `triage.verified`) are ours, not Sentry conventions.

## Quickstart (zero keys, offline)

```bash
git clone https://github.com/homesweetlove/test-failure-triage-agent.git
cd test-failure-triage-agent
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python -m triage_agent --demo            # runs buggy + fixed with the mock model
python scripts/benchmark.py --runs 7     # medians over repeated local runs
python scripts/build_viewer.py           # regenerates demo/trace_viewer.html
python -m pytest                         # test suite
```

Open `demo/trace_viewer.html` locally — or view the hosted version at https://homesweetlove.github.io/test-failure-triage-agent/ — to compare the two traces.

## Sending traces to Sentry (free Developer plan is enough)

```bash
export SENTRY_DSN="<your project DSN>"     # read from env only; never hard-coded
export SENTRY_ENVIRONMENT=demo
python -m triage_agent --demo
```

With a DSN set, the capture transport forwards every envelope to Sentry's HTTP
transport and still writes the local JSONL copy. In Sentry, open
**Dashboards → AI Agents** (Overview / Models / Tools), the trace's **AI Spans**
view, or **Conversations** (conversation ids `triage-buggy` / `triage-fixed`).

## Live Sentry Cloud verification

Two single-run mock-LLM traces were sent directly via `sentry-sdk 3.1.0` to Sentry Cloud (environment `demo-clean`, `Explore → Agents` and `Explore → Traces`):

| Run | Conversation ID | Trace ID | LLM Calls | Tool Calls | Tool Errors | Tokens (mock est.) | Root Duration |
|---|---|---|---:|---:|---:|---:|---:|
| buggy | `triage-buggy-clean-01` | `179e5677c7fe43f6a188af9c1c8d3767` | 7 | 6 | 4 | 6.8K | 188.35 ms |
| fixed | `triage-fixed-clean-01` | `a84fba3b1a724e0bb5a70b57e84cf33a` | 5 | 4 | 0 | 4.6K | 344.80 ms |

*(Both live runs used the short task prompt `"Triage the failing test run."`, so their estimated token counts are slightly lower than the 7-run CLI benchmark's 6456 / 4247 input tokens.)*

## Real model (optional)

```bash
# OpenAI
export OPENAI_API_KEY=...   # OPENAI_MODEL defaults to gpt-4o-mini
python -m triage_agent --demo --llm openai

# Local Ollama
export OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_MODEL=llama3.1
python -m triage_agent --demo --llm openai
```

The model must answer with the JSON action protocol described in
`triage_agent/llm.py`. This path is implemented but has not been exercised
against a live provider yet.

## Results: buggy vs fixed (local, mock model, SENTRY_DSN unset)

Median of 7 local runs per scenario (`artifacts/benchmark.json`):

| Metric | buggy | fixed |
|---|---:|---:|
| Verified fix | no | yes |
| `gen_ai.*` spans | 14 | 10 |
| Model-call spans (`gen_ai.chat`) | 7 | 5 |
| Tool spans (`gen_ai.execute_tool`) | 6 | 4 |
| Tool spans with error status | 4 | 0 |
| Retries of the same failed call | 3 | 0 |
| Input tokens (mock estimate, chars/4) | 6456 | 4247 |
| Output tokens (mock estimate, chars/4) | 553 | 543 |
| Agent time excluding verification (ms) | 2.238 | 177.453 |
| Verification step (ms) | 182.929 | 170.255 |
| End-to-end wall clock (ms) | 185.911 | 347.285 |

How to read this:

* The defect is visible in the trace as **4 `execute_tool read_source` spans
  with error status `FileNotFound`**, 3 of them flagged
  `triage.retry_of_failed_call = true`, plus **2 extra model calls** and
  **~52% more estimated input tokens** (6456 vs 4247) because each retry grows
  the conversation.
* **Latency is not the signal here.** With the mock model, model calls take
  microseconds. End-to-end time is dominated by pytest subprocesses (~170–180 ms
  each). The fixed run executes pytest twice (the agent's own `run_tests` check
  plus the independent verification), and the buggy run only once, so the fixed
  run is *slower* end-to-end. With a real model, each extra retry would also add
  real model latency; that has not been measured.
* Total span counts include SDK auto-instrumented `subprocess*` spans.

## Tests

Run `python -m pytest -q tests`. Tests cover log parsing (pytest and cargo),
path normalisation (buggy vs fixed, traversal), deterministic verification, the
buggy retry loop vs fixed outcome, and — through a custom `sentry_sdk`
transport — that the expected `gen_ai.invoke_agent`, `gen_ai.chat` and
`gen_ai.execute_tool` spans, parent/child links and attributes are emitted.

## Limitations

* Only one synthetic failure is included; the mock model's fix heuristic handles
  the "scalar subscript" pattern and otherwise proposes nothing.
* The mock backend does not model real LLM behaviour (nondeterminism, malformed
  JSON, latency, real tokenisation). A real-model run is still to do.
* `run_tests` supports pytest projects only; cargo logs are parsed but Rust
  projects are not executed.
* Verification relies on pytest text summaries and exit codes. Custom reporters can prevent verification. Passing tests do not prove semantic correctness.
* Cost is not computed locally; Sentry derives cost from model + tokens for
  models it knows. The mock model name will not resolve to a price.

## Contributing

Use Python 3.10+ and `python -m pip install -e ".[dev]"` in a virtual environment.
Unset SENTRY_DSN for offline tests. Include a synthetic regression case for changes to
parsing or verification. Run `python -m pytest -q tests` before opening a pull request.
Do not commit real logs, credentials or generated traces from private repositories.

## License

[Apache License 2.0](LICENSE)
