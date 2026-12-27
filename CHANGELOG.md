# Changelog

## Unreleased

The working package version is 0.4.0. There is no v1 tag and v1.0.0 remains unreleased. Marketplace and PyPI publication are pending.

### Added

- Read-only `analyze` for pytest, unittest, Jest, Vitest, cargo test and go test logs with Markdown, JSON and standalone HTML reports.
- Deterministic mock and five model adapters with offline contract tests, masking and external request controls.
- Composite GitHub Action with a job summary, report outputs and optional same-repository PR comments.
- Synthetic benchmark with 54 logs and one pytest patch case.
- `triage-agent` console command, package metadata, bilingual guides and contribution templates.
- [Real-world benchmark](benchmark_real/RESULTS.md) with 105 public OSS issue logs, repository-separated splits and an offline evaluator. Rules and scripted mock each scored 90.6% on dev and 76.9% on eval.

### Changed

- Improved classification of NoneType errors, intermittent failures, compiler diagnostics and stack exhaustion using dev examples.
- Hardened provider response parsing, prompt limits, retries, secret masking, HTML escaping and tracing failure handling. Added checks for invalid source files and unsafe pytest targets.
- Local pytest verification requires explicit trust or the bundled demo. Patch limits, baseline reproduction, focused checks and full regression checks constrain verification.

### Verification status

Live LLM calls, Rust and Go execution, hosted Action runs and live PR comments remain unverified. Historical Sentry Cloud traces used a mock model.
