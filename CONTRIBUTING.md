# Contributing

Pick a [starter task](docs/GOOD_FIRST_ISSUES.md) or describe the failure you want to reproduce. For sensitive findings follow [SECURITY.md](SECURITY.md).

## Local setup

Use Python 3.10+ in a trusted checkout. The suite runs pytest against local fixtures. Keep credentials out of the environment.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
unset SENTRY_DSN TRIAGE_ALLOW_EXTERNAL
python -m triage_agent analyze --log examples/pytest_failure.log
python -m pytest -q
```

## Making a change

- For a parser change, add a small synthetic failure and a passing or ambiguous case to `tests/test_parsers.py`. Check automatic detection and the explicit framework.
- For providers, use fake transports in `tests/test_providers.py`. Check redaction and failure behavior without network access.
- For verification, show that an unsupported success claim is rejected. Preserve analysis-only defaults. Only opt into local execution on a disposable host you control.
- For reports or Actions, exercise untrusted text and check that analysis cannot mark a patch verified. Use synthetic examples for screenshots.
- Keep [English](README.md) and [Korean](README.ko.md) usage in sync. Record user-visible changes under [Unreleased](CHANGELOG.md).

Run focused tests first, then the full suite. For packaging changes, install `build` in the virtual environment and run `python -m build`. Keep generated packages and private logs out of your PR. Include commands, outcomes and any checks you could not run. Identify mock results explicitly.
