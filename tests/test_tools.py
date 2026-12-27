import json
from pathlib import Path

import pytest

from triage_agent.verification import VerificationPolicy
from triage_agent.tools import (
    Toolbox, ToolError, normalize_path_buggy, normalize_path_fixed, parse_failure_log,
)

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "examples" / "sample_repo"
LOG = ROOT / "examples" / "pytest_failure.log"
CI_PATH = "/home/runner/work/sample_repo/sample_repo/src/calc.py"


def test_parse_pytest_log():
    p = parse_failure_log(LOG.read_text())
    assert p["kind"] == "pytest"
    assert p["failed_tests"] == ["tests/test_calc.py::test_add"]
    assert p["errors"][0]["type"] == "TypeError"
    assert p["target"] == {"path": CI_PATH, "line": 5, "in_test": False}


def test_parse_cargo_log():
    p = parse_failure_log((ROOT / "examples" / "cargo_failure.log").read_text())
    assert p["kind"] == "cargo"
    assert p["failed_tests"] == ["calc::tests::test_add"]
    assert p["target"]["path"] == "src/calc.rs" and p["target"]["line"] == 5


def test_buggy_normalizer_keeps_ci_absolute_path():
    assert normalize_path_buggy(CI_PATH, REPO) == Path(CI_PATH)
    assert not normalize_path_buggy(CI_PATH, REPO).exists()


@pytest.mark.parametrize("raw", [
    CI_PATH,
    "src/calc.py",
    "./src/calc.py",
    "sample_repo/src/calc.py",
    "C:\\ci\\sample_repo\\src\\calc.py",
])
def test_fixed_normalizer_maps_into_repo(raw):
    got = normalize_path_fixed(raw, REPO).resolve()
    assert got == (REPO / "src" / "calc.py").resolve()


def test_fixed_normalizer_blocks_traversal():
    tb = Toolbox(REPO, LOG, "fixed")
    with pytest.raises(ToolError):
        tb.read_source("../../../../etc/passwd")


def test_read_source_buggy_vs_fixed():
    with pytest.raises(ToolError) as e:
        Toolbox(REPO, LOG, "buggy").read_source(CI_PATH)
    assert e.value.error_type == "FileNotFound"
    out = Toolbox(REPO, LOG, "fixed").read_source(CI_PATH)
    assert out["resolved_path"] == "src/calc.py"
    assert "b[0]" in out["source"]


def test_run_tests_verification_is_deterministic():
    tb = Toolbox(REPO, LOG, "fixed", policy=VerificationPolicy(trusted_local=True))
    assert tb.run_tests(None)["passed"] is False
    patch = {"path": CI_PATH, "old": "return a + b[0]  # BUG: b is an int, not a sequence; should be a + b", "new": "return a + b"}
    res = tb.run_tests(patch)
    assert res["applied"] and res["passed"], res
    # original repo untouched
    assert "b[0]" in (REPO / "src" / "calc.py").read_text()
    bad = tb.run_tests({"path": "src/calc.py", "old": "not present", "new": "x"})
    assert not bad["passed"] and not bad["applied"]


def test_unknown_tool():
    with pytest.raises(ToolError):
        Toolbox(REPO, LOG).call("rm_rf", {})
