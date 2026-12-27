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


@pytest.mark.parametrize("framework,log,category", [
    ("pytest", "TypeError: expected bytes, not NoneType", "type_mismatch"),
    ("pytest", "TypeError: argument of type 'NoneType' is not iterable", "type_mismatch"),
    ("pytest", "TypeError: 'NoneType' object is not subscriptable", "null_reference"),
    ("pytest", "TypeError: bad\nAttributeError: 'NoneType' object has no attribute 'x'", "null_reference"),
    ("jest", "Cannot find module 'a'\nTypeError: Cannot read properties of null", "null_reference"),
    ("jest", "// TypeError: Cannot read properties of null\nTypeError: x is not a function", "type_mismatch"),
    ("jest", "RangeError: Maximum call stack size exceeded\nexpect(a).toBe(b)", "resource_exhaustion"),
    ("jest", 'DbError: The URI parameter must be a string, got "undefined"', "configuration_error"),
    ("go", "Tests fail intermittently\n--- FAIL: TestQueue (1s)", "flaky_test"),
    ("jest", "Passed on one rerun\nAssertionError: expected true", "flaky_test"),
    ("pytest", "Intermittent test failures\nAssertionError: bad", "flaky_test"),
    ("pytest", "Passed on a rerun\nTimeoutError: deadline exceeded", "timeout"),
    ("vitest", "Expected: 1\nsrc/a.ts:2:3 - TS2339: Property missing", "compilation_error"),
    ("jest", "error TS2732: Cannot find module 'data.json'", "dependency_error"),
    ("cargo", "error[E0432]: unresolved import x\nerror: could not compile app", "import_error"),
    ("cargo", "error[E0432]: unresolved import x\nerror[E0599]: no method found", "compilation_error"),
])
def test_diagnostic_precedence(framework, log, category):
    for mode in ("auto", framework):
        result = parse_failure_log(log, mode)
        assert result["category"] == category
        assert not result["passed"]


def test_intermittent_in_passing_test_name():
    result = parse_failure_log("test_intermittent_network PASSED\n1 passed")
    assert result["passed"] and result["category"] == "unknown"


@pytest.mark.parametrize("message", ["Handled ValueError: invalid input", "caught KeyError: name"])
@pytest.mark.parametrize("summary", ["1 passed in 0.02s", "Ran 1 test in 0.002s\n\nOK"])
def test_handled_exception_in_passing_python_suite(message, summary):
    assert parse_failure_log(message + "\n" + summary)["passed"]
    assert parse_failure_log(summary + "\n" + message)["passed"]
    for extra in ("FAILED tests/test_sample.py::test_x", "1 failed", "ValueError: uncaught",
                  "ERROR: test_x", "Traceback (most recent call last):\nRuntimeError: bad"):
        assert not parse_failure_log(message + "\n" + summary + "\n" + extra)["passed"]
    assert not parse_failure_log(message)["passed"]


def test_unittest_verbose_ok_does_not_span_lines():
    log = ("test_warning (sample.Test.test_warning) ... test_control.py:5: UserWarning: old\n"
           "ok\n\n-------\nRan 1 test in 0.001s\n\nOK\n")
    result = parse_failure_log(log)
    assert result["framework"] == "unittest" and result["passed"]
    assert parse_failure_log("ok\texample.org/demo\t0.002s")["framework"] == "go"
