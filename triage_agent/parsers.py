"""Extract diagnostics from untrusted text. Never resolve paths or execute log content."""
from __future__ import annotations

import re

_DETECT = {
    "go": r"^--- FAIL:|^=== RUN|\.go:\d+|^ok[ \t]+\S+[ \t]+",
    "cargo": r"panicked at|\.rs:\d+|^test result:|^test \S+ \.\.\. FAILED|cargo test",
    "unittest": r"^(?:FAIL|ERROR): test|^Ran \d+ tests? in|^FAILED \(",
    "vitest": r"vitest|❯|^[ \t]*FAIL\s+\S+\.[cm]?[jt]sx?\s+>",
    "jest": r"jest|^[ \t]*(?:FAIL\s+|● |✕ |Tests:\s+)",
    "pytest": r"pytest|\.py[: ]|^FAILED |\b\d+ passed",
}
_EXPLICIT_FLAKY = r"\bflaky\b|\bpassed (?:on|after) retr(?:y|ies)\b"
_RULES = {
    "flaky_test": (
        _EXPLICIT_FLAKY
        + r"|\bpassed (?:on|after) (?:(?:a|one|the|first|\d+) )?(?:retries|retry|re-?runs?)\b"
        r"|\bintermittent(?:ly)? (?:test )?fail(?:s|ed|ing|ures?)?\b"
        r"|\bfail(?:s|ed|ing|ures?)? intermittently\b"
    ),
    "resource_exhaustion": r"memoryerror|out of memory|oomkilled|no space left|too many open files|resource exhausted|maximum call stack size exceeded",
    "timeout": r"timeouterror|timed? out|\btimeout\b|deadline exceeded",
    "environment_mismatch": r"version mismatch|unsupported (?:python|node|runtime|version)|requires python|incompatible version|wrong (?:python|node) version",
    "configuration_error": r"envvalidationerror|config(?:uration)?error|invalid config|missing (?:required )?(?:config|env)|environment variable .*not set|improperlyconfigured|\buri\b.{0,10}parameter.{0,80}must be a string, got [\"']?undefined\b",
    "dependency_error": r"cannot find module|missing dependency|failed to (?:resolve|select|load|get).*depend|dependency (?:conflict|error)|no required module provides",
    "import_error": r"importerror|modulenotfounderror|no module named|cannot import|unresolved import|error collecting",
    "compilation_error": (
        r"failed to compile\b|syntaxerror|compil(?:ation error|ation failed|e error)|could not compile"
        r"|error\[E\d+\]|\bTS\d{4,5}:|error TS\d+\b|build failed|undefined:"
    ),
    "null_reference": (
        r"\bnonetype['\"]? object (?:has no attribute|is not (?:subscriptable|callable))"
        r"|assignment to entry in nil map|Option::unwrap\(\).{0,12}\bNone\b"
        r"|cannot destructure property .{1,160} as it is (?:undefined|null)"
        r"|nullpointer|nullreference|nil pointer|cannot read (?:properties|property).*?(?:null|undefined)|null reference"
    ),
    "index_error": r"indexerror|index out of (?:range|bounds)|slice bounds|out of bounds",
    "type_mismatch": r"panic: (?:interface conversion:|reflect: call of reflect\.Value\.)|typeerror|type mismatch|mismatched types|not subscriptable|is not a function",
    "assertion_failure": r"Failed: DID NOT RAISE\b|assertion(?:error| failed| .*failed)|\bassert\b|expect\(|\bexpected\b|\bgot\b.*\bwant\b|not equal",
}
CATEGORIES = (*_RULES, "unknown")


def classify(text: str) -> str:
    return next((name for name, pattern in _RULES.items() if re.search(pattern, text, re.I)), "unknown")


_NAMES = {
    "pytest": r"^(?:FAILED|ERROR) (.+?)(?: - .*)?$",
    "unittest": r"^(?:FAIL|ERROR): (.+)$",
    "cargo": r"^test (\S+) \.\.\. FAILED$",
    "go": r"^--- FAIL: (\S+)",
    "jest": r"^● (.+)$",
    "vitest": r"^FAIL\s+\S+\s+>\s+(.+)$",
}
_FRAME = re.compile(r"""(?:^|[\s(\"'])([^\s("'<>]+\.(?:py|[cm]?[jt]sx?|rs|go))(?::|", line )(\d{1,9})\b(?::\d+)?""")
_ERROR = re.compile(r"(?:^|\s)([\w.]*(?:Error|Exception)\b|panic\b|error\[E\d+\]|error\b|TS\d{4,5}(?=:)):?\s*(.*)$")


def parse_failure_log(text: str, framework: str = "auto") -> dict:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    if framework == "auto":
        framework = next((k for k, p in _DETECT.items() if re.search(p, text, re.I | re.M)), "unknown")
    elif framework not in _NAMES:
        raise ValueError("Unsupported test framework")
    names, frames, errors, short_names = [], [], [], []
    suite = None
    # A printed, explicitly handled exception is not a traceback. Only
    # discount it when a Python runner also reports a completed passing run.
    python_success = framework in ("pytest", "unittest", "unknown") and bool(re.search(
        r"^(?:[= \t]*\d+ passed in [\d.]+s[= \t]*\r?$|Ran \d+ tests? in [\d.]+s\s+OK\r?$)",
        text, re.M))
    lines = text.splitlines()
    for i, raw in enumerate(lines):
        line = raw.strip()
        if framework in _NAMES and (match := re.match(_NAMES[framework], line)):
            names.append(match[1])
        if framework in ("jest", "vitest"):
            if match := re.match(r"^FAIL\s+(\S+)", line):
                suite = match[1]
            if match := re.match(r"^[×✕✖x]\s+(.+?)(?:\s+\(?\d+\s*ms\)?)?$", line):
                short_names.append(match[1])
        frame = _FRAME.search(line)
        if frame and int(frame[2]):
            frames.append((frame[1], int(frame[2])))
        # Code examples in issue reports can quote unrelated exceptions.
        if line.startswith(("//", "# ")):
            continue
        if "panicked at" in line:
            msg = line.split("panicked at", 1)[1].strip()
            if frame:
                msg = line[frame.end():].strip(": ") or (lines[i + 1].strip() if i + 1 < len(lines) else "")
            elif re.search(r"\.rs:\d+:\d+:$", msg) and i + 1 < len(lines):
                # Redacted paths (for example /home/<user>/...) need not
                # match the path extractor to identify the next-line panic.
                msg = lines[i + 1].strip()
            errors.append(("panic", msg))
        elif match := _ERROR.search(line):
            prefix = line[:match.start(1)].strip()
            if (python_success and match[1].endswith(("Error", "Exception"))
                    and re.fullmatch(r"(?:\S+\.py\s+)?(?:handled|caught)", prefix, re.I)):
                continue
            errors.append(match.groups())
        elif framework == "go" and frame and (msg := line[frame.end():].strip(": ")):
            errors.append(("failure", msg))
        elif re.match(r"^(?:E\s+assert|expect\(|Expected|Cannot find module)", line, re.I):
            errors.append(("assertion" if "module" not in line else "dependency", line))
    failed = list(dict.fromkeys(names or short_names))
    if framework == "pytest":
        frames = [f for f in frames if not f[0].replace("\\", "/").split("/")[-1].startswith("test_")] or frames
    path, number = frames[-1] if frames else (suite, None)
    if not path and failed and framework == "pytest" and "::" in failed[0]:
        path = failed[0].split("::", 1)[0]
    if len(failed) > 1:
        path, number = None, None
    diagnostic = "\n".join(f"{kind}: {msg}" for kind, msg in errors)
    error_type, message = errors[0] if errors else (None, None)
    category = classify(diagnostic)
    # A final concrete exception or compiler code can supersede earlier
    # failures. Keep bare exception names and build summaries secondary.
    for kind, msg in reversed(errors):
        if not msg or not (
            kind.endswith(("Error", "Exception")) or kind.startswith(("panic", "error[", "TS"))
        ):
            continue
        specific = classify(f"{kind}: {msg}")
        if specific != "unknown" and (specific != "assertion_failure" or kind == "panic"):
            category = specific
            error_type, message = kind, msg
        break
    # An exception raised while evaluating assert is not a failed comparison.
    # Preserve the taxonomy when no specific category covers the exception.
    last_exception = next(((k, m) for k, m in reversed(errors)
                           if k.endswith(("Error", "Exception")) and m), None)
    if (framework == "pytest" and last_exception
            and last_exception[0] in ("KeyError", "ZeroDivisionError", "ValueError")
            and category in ("unknown", "assertion_failure")
            and len(failed) <= 1):
        error_type, message = last_exception
        category = "unknown"
    elif category == "unknown":
        category = classify(text)
    elif re.search(_EXPLICIT_FLAKY, text, re.I) or (
        category == "assertion_failure" and re.search(_RULES["flaky_test"], text, re.I)
    ):
        category = "flaky_test"
    failure = re.search(r"\b[1-9]\d* (?:failed|errors?)\b|^[ \t]*(?:FAIL(?:ED)?\b|ERROR\b|--- FAIL:)", text, re.M)
    success = re.search(r"\b\d+ passed\b|^OK\s*$|^PASS\b|^ok[ \t]+\S+|test result: ok", text, re.M)
    passed = bool(success and not (failed or failure or errors or category == "flaky_test"))
    if not message and category != "unknown" and not passed:
        message = next((s.strip() for s in lines if classify(s) == category), None)
    return dict(framework=framework, failed_tests=failed, file=path, line=number,
                error_type=error_type, error_message=message, category=category, passed=passed)
