# TASKS

Current package **0.4.0** (unreleased) on `feature/production-readiness`.
See the [benchmarks](README.md#benchmarks) for rule-based and scripted mock results.
The real LLM benchmark was not run (no API keys).

## Historical phases 1–8

Versions, test counts and environment details below refer to the original branch.

Branch: `feature/llm-github-actions` (base main 488cfb6). Baseline: 40 tests passed (Python 3.12, `.venv`).
Environment: node present; cargo/go absent (recorded, not faked). No LLM API keys; no paid calls.

- [x] Phase 1 providers (OpenAI/Anthropic/Gemini/Ollama/OpenAI-compat/Mock), masking, limits, retries, structured output, contract tests
- [x] Phase 2 parsers (pytest/unittest/Jest/Vitest/cargo/go), 12 error categories plus unknown, analysis schema, md/json report, CLI analyze
- [x] Phase 3 verification hardening (limits, no test weakening, analysis-only when no isolation)
- [x] Phase 4 action.yml + entrypoint + example/self-test workflows, job summary, PR comment opt-in dedupe (hosted mock self-test passed, sequential bot comment updates verified in PR #7)
- [x] Phase 5 benchmark with 54 synthetic logs, 27 per split. A–C ran offline. D/E recorded as `not_run` without an API key. Separate hosted tests now generate real Go and Rust failure logs.
- [x] Phase 6 standalone HTML report, responsive light/dark layout, CLI and synthetic demo
- [x] Phase 7 bilingual READMEs, contributor and security guides, changelog, templates, starter issues, publication checklists and 0.3.0 package metadata with triage-agent CLI
- [x] Phase 8 full tests, static checks, package build, workflow YAML validation, secret scan. The original push attempt failed (see [progress](PROGRESS.md)).
