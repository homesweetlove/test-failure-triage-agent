import pytest

from triage_agent.parsers import classify, parse_failure_log


@pytest.mark.parametrize("framework,log,test,path,kind", [
    ("pytest", "E   TypeError: bad\nsrc/x.py:7: TypeError\nFAILED t.py::test_x", "t.py::test_x", "src/x.py", "TypeError"),
    ("unittest", 'FAIL: test_x (t.C)\n  File "t.py", line 7, in test_x\nAssertionError: bad', "test_x (t.C)", "t.py", "AssertionError"),
    ("jest", "FAIL t.test.js\n ● add › sums\nTypeError: bad\n at sum (src/x.js:7:1)", "add › sums", "src/x.js", "TypeError"),
    ("vitest", " FAIL  t.test.ts > sums\nAssertionError: bad\n ❯ t.test.ts:7:5", "sums", "t.test.ts", "AssertionError"),
    ("cargo", "test x::add ... FAILED\nthread 'x::add' panicked at src/x.rs:7:2:\nbad", "x::add", "src/x.rs", "panic"),
    ("go", "--- FAIL: TestAdd (0.00s)\n    x_test.go:7: bad\nFAIL", "TestAdd", "x_test.go", "failure"),
])
def test_frameworks(framework, log, test, path, kind):
    parsed = parse_failure_log(log)
    assert parsed == parse_failure_log(log, framework)
    assert parsed["framework"] == framework and parsed["failed_tests"] == [test]
    assert parsed["file"] == path and parsed["line"] == 7
    assert parsed["error_type"] == kind and parsed["error_message"] == "bad"


@pytest.mark.parametrize("message,category", [
    ("AssertionError", "assertion_failure"), ("TypeError", "type_mismatch"),
    ("TypeError: Cannot read properties of undefined", "null_reference"),
    ("panic: index out of range", "index_error"), ("Cannot find module foo", "dependency_error"),
    ("ImportError", "import_error"), ("TimeoutError", "timeout"), ("invalid config", "configuration_error"),
    ("MemoryError", "resource_exhaustion"), ("passed on retry", "flaky_test"),
    ("error[E0308]: mismatched types", "compilation_error"), ("version mismatch", "environment_mismatch"),
    ("something happened", "unknown"),
])
def test_classify(message, category):
    assert classify(message) == category


def test_mixed_summary_and_multiple_failures():
    data = parse_failure_log("FAILED a.py::test_a\nFAILED b.py::test_b\nb.py:5: TypeError\n2 failed, 1 passed")
    assert not data["passed"] and data["line"] is None and len(data["failed_tests"]) == 2
