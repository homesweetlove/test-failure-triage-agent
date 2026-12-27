# Changelog

## Unreleased

The working package version is 0.4.0. There is no v1 tag and v1.0.0 remains unreleased. Marketplace and PyPI publication are pending.

### Added

- Read-only `analyze` for pytest, unittest, Jest, Vitest, cargo test and go test logs with Markdown, JSON and standalone HTML reports.
- Deterministic mock and five model adapters with offline contract tests, masking and external request controls.
- Composite GitHub Action with a job summary, report outputs and optional same-repository PR comments.
- Synthetic benchmark with 54 logs and one pytest patch case.
- `triage-agent` console command, package metadata, bilingual guides and contribution templates.
- [Original real-log benchmark](benchmark_real/ERROR_ANALYSIS.md) with repository-separated splits. Rules and the scripted mock each scored 90.6% on dev and 76.9% on eval. Rule-based accuracy was 83.8% (88/105) overall.
- [Public subset](benchmark_real/RESULTS.md) after the 2026-12-28 license audit excluded 12 excerpts. Rules scored 86.0% (80/93). The changed denominator prevents direct comparison.
- [Independent holdout2](benchmark_real/holdout2/README.md) with 35 older logs from different repositories. Untuned rules scored 88.6% (31/35), with 11.4% confident-wrong (4/35).
- Dry-run runner for Gemini and Ollama. The real LLM benchmark was not run (no API keys).

### Changed

- Improved classification of NoneType errors, intermittent failures, compiler diagnostics and stack exhaustion using dev examples.
- Hardened provider response parsing, prompt limits, retries, secret masking, HTML escaping and tracing failure handling. Added checks for invalid source files and unsafe pytest targets.
- Local pytest verification requires explicit trust or the bundled demo. Patch limits, baseline reproduction, focused checks and full regression checks constrain verification.

### Verification status

Live LLM calls, Rust and Go execution, hosted Action runs and live PR comments remain unverified. Historical Sentry Cloud traces used a mock model.
