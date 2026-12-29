# PyPI preparation

**Unpublished.** The working version is 1.0.0. Building distributions locally does not publish them.

- [ ] Confirm ownership and availability of `test-failure-triage-agent`, project URLs and the approved publisher identity.
- [ ] Check version consistency in `pyproject.toml`, `triage_agent/__init__.py` and release notes. Review license, dependencies and README rendering. Check relative links from PyPI.
- [ ] Run the offline suite and build from a clean, trusted checkout in a fresh virtual environment.

```bash
python -m pip install -e ".[dev]" build twine
unset SENTRY_DSN TRIAGE_ALLOW_EXTERNAL
python -m pytest -q
python -m build
python -m twine check --strict dist/*
```

- [ ] Inspect the source archive and wheel contents for missing modules, license files, unexpected data or secrets. Record hashes.
- [ ] Install the wheel with dependencies in a new environment outside the checkout. Run `triage-agent analyze --log /absolute/path/to/examples/pytest_failure.log --format json` and check for `type_mismatch` and `verified=false`. Repeat for the source distribution. The demo needs a source checkout.
- [ ] Verify supported Python versions, review release notes and configure a restricted publishing environment. Plan a TestPyPI rehearsal with separate approval.
- [ ] Obtain explicit publication approval. After publication, verify metadata, hashes and a fresh install from PyPI before advertising availability.

For the first release, configure a pending publisher at
https://pypi.org/manage/account/publishing/ with project `test-failure-triage-agent`,
owner `homesweetlove`, repository `test-failure-triage-agent`, workflow
`publish-pypi.yml` and environment `pypi`. The owner can manually dispatch the
workflow on main after reviewing the GitHub release. It downloads the two
v1.0.0 assets and checks their hashes. No long-lived API token is needed.
