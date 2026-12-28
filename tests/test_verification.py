"""Regression cases for local verification, independent of the tracing SDK."""
import json
from pathlib import Path

import pytest

from triage_agent.llm import LLMError, MockLLM, parse_action
from triage_agent.verification import VerificationPolicy
from triage_agent.tools import ToolError, Toolbox, parse_failure_log

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LOG = EXAMPLES / "pytest_failure.log"
REPO = EXAMPLES / "sample_repo"


@pytest.fixture
def box():
    return Toolbox(REPO, LOG, policy=VerificationPolicy(trusted_local=True))


def test_real_baseline_and_fix(box):
    parsed = parse_failure_log(LOG.read_text())
    src = box.read_source("src/calc.py", line=5, context=0)
    assert src["start_line"] == 5 and len(src["raw_lines"]) == 1
    patch = MockLLM._propose_patch(parsed, src)
    result = box.verify_patch(patch)
    assert result["passed"], result
    assert result["baseline"]["failed_tests"] == ["tests/test_calc.py::test_add"]
    assert "b[0]" in (REPO / "src/calc.py").read_text()


@pytest.mark.parametrize("before", [
    {"exit_code": 0, "failed_tests": []},
    {"exit_code": 1, "failed_tests": ["test_other.py::test_other"]},
    {"exit_code": 2, "failed_tests": ["tests/test_calc.py::test_add"]},
    {"reason": "pytest timed out"},
])
def test_reject_unreproduced_failure(box, monkeypatch, before):
    calls = []
    def run(patch=None):
        calls.append(patch)
        return before
    monkeypatch.setattr(box, "run_tests", run)
    assert not box.verify_patch({"path": "src/calc.py"})["passed"]
    assert calls == [None]


@pytest.mark.parametrize("patch", [
    "invalid", {}, {"path": "src/calc.py", "old": "b[0]", "new": "b[0]"},
    {"path": "src/calc.py", "old": "b[0]", "new": "b\npass"},
    {"path": "tests/test_calc.py", "old": "5", "new": "6"},
    {"path": "../src/calc.py", "old": "b[0]", "new": "b"},
])
def test_reject_bad_patches(box, patch):
    assert not box.run_tests(patch)["applied"]


def test_log_scope(box):
    with pytest.raises(ToolError):
        box.read_failure_log(str(REPO / "src/calc.py"))


def test_multiple_failures_and_ansi():
    parsed = parse_failure_log("\033[31mFAILED a.py::test_one\033[0m\nFAILED b.py::test_two\nsrc/a.py:9: TypeError")
    assert len(parsed["failed_tests"]) == 2 and parsed["target"] is None


@pytest.mark.parametrize("action", [{"tool": "x", "final": {}}, {"final": []}, {"tool": "x", "arguments": 1}])
def test_invalid_action(action):
    with pytest.raises(LLMError):
        parse_action(json.dumps(action))


def test_timeout(box, monkeypatch):
    import subprocess
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("pytest", 120)
    monkeypatch.setattr(subprocess, "run", timeout)
    assert box.run_tests()["reason"] == "pytest timed out"

def test_skipped_target_is_not_verified(box, monkeypatch):
    responses = iter([
        {"exit_code": 1, "failed_tests": ["tests/test_calc.py::test_add"]},
        {"passed": True, "applied": True, "passed_tests": ["tests/test_calc.py::test_other"]},
    ])
    monkeypatch.setattr(box, "run_tests", lambda patch=None, **kwargs: next(responses))
    assert not box.verify_patch({"path": "src/calc.py"})["passed"]
