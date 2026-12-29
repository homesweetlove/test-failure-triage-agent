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


@pytest.mark.parametrize("kind,detail,hint", [
    ("KeyError", "'retry'", "key"),
    ("ZeroDivisionError", "division by zero", "denominator"),
    ("ValueError", "invalid literal for int() with base 10: '12ms'", "integer"),
])
def test_exception_during_assertion_evaluation(kind, detail, hint):
    from triage_agent.analysis import analyze_log

    log = (f">   assert operation(value) == expected\nE   {kind}: {detail}\n"
           f"tests/test_x.py:7: {kind}\nFAILED tests/test_x.py::test_eval - {kind}: {detail}\n1 failed")
    result = analyze_log(log)
    assert result.category == "unknown" and result.confidence == "low"
    assert result.evidence == [f"{kind}: {detail}"]
    assert hint in result.recommended_fix.lower()
    assert not result.verified


def test_real_assertion_is_not_hidden_by_error_in_trace():
    log = ("KeyError: 'old'\nDuring handling of the above exception:\n"
           "E   AssertionError: expected a value\nFAILED test_a.py::test_x")
    assert parse_failure_log(log)["category"] == "assertion_failure"


def test_rust_panic_after_build_output():
    log = ("error: could not compile component\n"
           "thread 'add' panicked at /home/<user>/src/lib.rs:6:7:\n"
           "assertion `left == right` failed\n  left: 4\n right: 5\n"
           "test result: FAILED. 0 passed; 1 failed\nerror: test failed")
    parsed = parse_failure_log(log)
    assert parsed["category"] == "assertion_failure"
    assert parsed["error_type"] == "panic"


@pytest.mark.parametrize("diagnostic,expected", [
    ("panic: reflect: call of reflect.Value.IsNil on array Value", "type_mismatch"),
    ("panic: interface conversion: interface {} is nil, not bool", "type_mismatch"),
    ("panic: assignment to entry in nil map", "null_reference"),
    ("thread 'a' panicked at src/lib.rs:1:1:\ncalled `Option::unwrap()` on a `None` value", "null_reference"),
    ("thread 'a' panicked at src/lib.rs:1:1:\nFailed to compile test foo", "compilation_error"),
    ("FAILED test_x.py::test_wrong - Failed: DID NOT RAISE <class 'ValueError'>", "assertion_failure"),
    ("EnvValidationError: API_URL is not set.", "configuration_error"),
    ("TypeError: Cannot destructure property 'x' of 'y' as it is undefined.", "null_reference"),
])
def test_runtime_diagnostics(diagnostic, expected):
    assert parse_failure_log(diagnostic)["category"] == expected
