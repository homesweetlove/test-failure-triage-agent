import json
from pathlib import Path

import pytest

from benchmark_real import collect


@pytest.mark.parametrize("slashes", ["\\", "\\\\"])
def test_mask_windows_home(slashes):
    raw = slashes.join(["D:", "Users", "sample-account", "AppData", "trace.log"])
    masked, applied = collect.redact(raw)
    assert "sample-account" not in masked and masked.endswith("trace.log")
    assert applied == ["windows_user_path x1"]


def test_mask_url_username():
    text, _ = collect.redact("postgres://sample-account@localhost/db")
    assert text == "postgres://<redacted>@localhost/db"


def test_excluded_cases_have_no_diagnostics():
    root = Path(__file__).resolve().parents[1] / "benchmark_real"
    manifest = json.loads((root / "license_audit.json").read_text(encoding="utf-8"))
    excluded = {item["source_url"] for item in manifest["excluded_log_manifest"]}
    cases = json.loads((root / "cases.json").read_text(encoding="utf-8"))
    assert {c["source"]["url"] for c in cases if c["log"] is None} == excluded
    for case in cases:
        if case["source"]["url"] in excluded:
            assert case["expected"]["primary_error"] is None
            assert "primary:" not in case["expected"]["rationale"]
