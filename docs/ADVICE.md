# Optional model advice

Use the parser for the diagnosis and a model for a second opinion. This path never requests a patch, invokes a repository tool or marks a fix verified. It is separate from the traced agent.

| Mode | When a model is called | Who decides the diagnosis |
|---|---|---|
| `direct` (default) | Original provider behavior | Selected provider |
| `hybrid` | Each nonempty failing log | Parser |
| `selective` | Parser returns low confidence or an unknown category | Parser |

The mock provider never calls a model. The two advice modes skip passing logs. They send the category and a masked excerpt around a locally chosen diagnostic. The excerpt has up to six previous nonempty lines, the diagnostic and up to three following lines. Each line is trimmed to 320 characters. The diagnostic also appears as a separate field. Masking is best effort. Review the entire input before enabling any model.

## Run

Start an OpenAI-compatible server with a local model, then use the server's actual model ID.

```bash
export LLM_BASE_URL=http://127.0.0.1:8080/v1
python -m triage_agent analyze --log examples/pytest_failure.log \
  --provider openai-compatible --model local --mode hybrid --format json
```

For Ollama use `--provider ollama --model llama3.2` with an installed model. A hosted CI runner needs its own endpoint. Only use trusted runners and trusted logs. External providers retain the explicit consent and credential checks. The CLI and Action do not retry advice calls.

For GitHub Actions add `mode: selective` alongside `provider` and `test-log` in the existing step. The output `steps.triage.outputs.advice-status` reports one of these values.

| Status | Meaning |
|---|---|
| available | A structured, unverified suggestion is attached |
| fallback | Request refused, unavailable, over budget or invalid response |
| skipped | Parser confidence was sufficient or there was no context |
| disabled | Mock provider selected on a case eligible for advice |
| none | Direct mode, passing log or no completed diagnosis |

JSON keeps its original fields and adds an optional `advice` object on failing logs. Its `line` counts input log lines from 1. The top-level `line` still identifies a source-code line. The local parser chooses the excerpt. The model can supply only `explanation` and `next_step`. Invalid JSON, duplicate or extra fields, unsafe control characters and oversized replies trigger fallback. Input errors and invalid provider configuration can still prevent analysis. Never execute advice automatically.

## CPU integration pilot

A single development run used the repository's 35 holdout2 logs and a loopback OpenAI-compatible adapter on a cloud CPU. [Case timings and token counts](advice-pilot.csv) omit log text and model replies.

- Qwen2.5-0.5B-Instruct GGUF Q4_K_M, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
- llama-cpp-python 0.3.38, Python 3.12, CPU, 4 inference threads, 5 batch threads, 4096 context, temperature 0, seed 42, JSON mode and a server-side 215-token output limit. One synthetic warm-up preceded the measured logs.
- Selective routing skipped 21 of 35 requests. Of 14 attempts, 13 returned structurally valid advice and one fell back. Median elapsed time across attempts was 4.58 s including local analysis. The adapter reported 3,818 input and 1,132 output tokens. No paid API was used.
- All 35 parser results matched the rules-only run. This is an invariant, not an improvement in classification accuracy. In an earlier development pass on these logs, only 10 of 14 replies passed validation. We adjusted the prompt and diagnostic selection after observing that run. This set is no longer untouched for evaluating advice.
- Schema acceptance does not measure usefulness. On the synthetic warm-up the model identified the integer indexing problem but incorrectly described integer addition as producing a sequence. Review all recommendations. No external provider, live PR comment or production workload was evaluated.

From a source checkout, preview routing without requests. Append `--yes` to contact an already running trusted loopback server. Both the model and server settings affect the results. The script never loads a model itself.

```bash
python scripts/benchmark_advice.py --model local
python scripts/benchmark_advice.py --model local --yes
```

The replay accepts loopback endpoints only, supplies no API key, and records structured status and timing, not diagnosis quality. Check that your server does not forward requests.

A [follow-up on 20 short issue excerpts](../experiments/cpu_advice/README.md#short-issue-excerpts--2026-12-29) found 19 category matches with rules and zero with standalone Qwen2.5 0.5B. Keep the parser's category when adding optional advice.
