"""Extract diagnostics from untrusted text. Never resolve paths or execute log content."""
from __future__ import annotations

import re

_DETECT = {
    "go": r"^--- FAIL:|^=== RUN|\.go:\d+|^ok\s+\S+\s+",
    "cargo": r"panicked at|\.rs:\d+|^test result:|^test \S+ \.\.\. FAILED|cargo test",
    "unittest": r"^(?:FAIL|ERROR): test|^Ran \d+ tests? in|^FAILED \(",
    "vitest": r"vitest|❯|^\s*FAIL\s+\S+\.[cm]?[jt]sx?\s+>",
    "jest": r"jest|^\s*(?:FAIL\s+|● |✕ |Tests:\s+)",
    "pytest": r"pytest|\.py[: ]|^FAILED |\d+ passed",
}
_RULES = {
    "flaky_test": r"\bflaky\b|passed (?:on|after) retr|intermittent failure",
    "resource_exhaustion": r"memoryerror|out of memory|oomkilled|no space left|too many open files|resource exhausted",
    "timeout": r"timeouterror|timed? out|\btimeout\b|deadline exceeded",
    "environment_mismatch": r"version mismatch|unsupported (?:python|node|runtime|version)|requires python|incompatible version|wrong (?:python|node) version",
    "configuration_error": r"config(?:uration)?error|invalid config|missing (?:required )?(?:config|env)|environment variable .*not set|improperlyconfigured",
    "dependency_error": r"cannot find module|missing dependency|failed to (?:resolve|select|load|get).*depend|dependency (?:conflict|error)|no required module provides",
    "import_error": r"importerror|modulenotfounderror|no module named|cannot import|unresolved import|error collecting",
    "compilation_error": r"syntaxerror|compil(?:ation error|ation failed|e error)|could not compile|error\[E\d+\]|error TS\d+|build failed|undefined:",
    "null_reference": r"nonetype|nullpointer|nullreference|nil pointer|cannot read (?:properties|property).*?(?:null|undefined)|null reference",
    "index_error": r"indexerror|index out of (?:range|bounds)|slice bounds|out of bounds",
    "type_mismatch": r"typeerror|type mismatch|mismatched types|not subscriptable|is not a function",
    "assertion_failure": r"assertion(?:error| failed| .*failed)|\bassert\b|expect\(|\bexpected\b|\bgot\b.*\bwant\b|not equal",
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
_ERROR = re.compile(r"(?:^|\s)([\w.]*(?:Error|Exception)|panic|error(?:\[E\d+\])?)\b:?\s*(.*)$")


def parse_failure_log(text: str, framework: str = "auto") -> dict:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    if framework == "auto":
        framework = next((k for k, p in _DETECT.items() if re.search(p, text, re.I | re.M)), "unknown")
    elif framework not in _NAMES:
        raise ValueError("Unsupported test framework")
    names, frames, errors, short_names = [], [], [], []
    suite = None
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
        if "panicked at" in line:
            msg = line.split("panicked at", 1)[1].strip()
            if frame:
                msg = line[frame.end():].strip(": ") or (lines[i + 1].strip() if i + 1 < len(lines) else "")
            errors.append(("panic", msg))
        elif match := _ERROR.search(line):
            errors.append(match.groups())
        elif framework == "go" and frame and (msg := line[frame.end():].strip(": ")):
            errors.append(("failure", msg))
        elif re.match(r"^(?:E\s+assert|expect\(|Expected|Cannot find module)", line, re.I):
            errors.append(("assertion" if "module" not in line else "dependency", line))
    failed = list(dict.fromkeys(names or short_names))
    if framework == "pytest":
        frames = [f for f in frames if not f[0].split("/")[-1].startswith("test_")] or frames
    path, number = frames[-1] if frames else (suite, None)
    if not path and failed and framework == "pytest" and "::" in failed[0]:
        path = failed[0].split("::", 1)[0]
    if len(failed) > 1:
        path, number = None, None
    diagnostic = "\n".join(f"{kind}: {msg}" for kind, msg in errors)
    category = classify(diagnostic)
    if category == "unknown" or re.search(r"\bflaky\b|passed (?:on|after) retr", text, re.I):
        category = classify(text)
    failure = re.search(r"\b[1-9]\d* (?:failed|errors?)\b|^\s*(?:FAIL(?:ED)?\b|ERROR\b|--- FAIL:)", text, re.M)
    success = re.search(r"\b\d+ passed\b|^OK\s*$|^PASS\b|^ok\s+|test result: ok", text, re.M)
    passed = bool(success and not (failed or failure or errors or category == "flaky_test"))
    error_type, message = errors[0] if errors else (None, None)
    if not message and category != "unknown" and not passed:
        message = next((s.strip() for s in lines if classify(s) == category), None)
    return dict(framework=framework, failed_tests=failed, file=path, line=number,
                error_type=error_type, error_message=message, category=category, passed=passed)
