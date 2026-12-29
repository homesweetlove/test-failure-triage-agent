"""Read-only analysis. Only independent verification can establish a passing fix."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from difflib import unified_diff

from .parsers import CATEGORIES, parse_failure_log
from .redaction import mask_secrets


_GUIDANCE = {
    "assertion_failure": "Compare actual and expected values against the test contract.",
    "type_mismatch": "Check the failing operation and the types supplied by its caller.",
    "null_reference": "Trace where the missing value originates and check the expected null handling.",
    "index_error": "Compare the requested index with the collection length at the failing frame.",
    "dependency_error": "Check dependency declarations and restore the locked versions.",
    "import_error": "Check the import path and installed modules in the test environment.",
    "timeout": "Identify the blocked operation and check its termination conditions.",
    "configuration_error": "Compare required settings with the test configuration.",
    "resource_exhaustion": "Measure resource usage and check for leaks or restrictive limits.",
    "flaky_test": "Repeat the test with the same seed and check for shared state or timing dependencies.",
    "compilation_error": "Resolve the first compiler diagnostic and rebuild before rerunning tests.",
    "environment_mismatch": "Compare runtime and toolchain versions with the project requirements.",
}


@dataclass
class AnalysisResult:
    failed_tests: list[str] = field(default_factory=list)
    file: str | None = None
    line: int | None = None
    category: str = "unknown"
    root_cause_candidates: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confidence: str = "low"
    uncertainty: str = ""
    recommended_fix: str = ""
    unified_diff: str | None = None
    verified: bool = False
    needs_confirmation: list[str] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> AnalysisResult:
        if not isinstance(data, dict) or data.keys() != cls.__dataclass_fields__.keys():
            raise ValueError("Unexpected analysis fields")
        result = cls(**data)
        for items in (result.failed_tests, result.root_cause_candidates, result.evidence, result.needs_confirmation):
            if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
                raise ValueError("Expected a list of strings")
        if (result.category not in CATEGORIES or result.confidence not in ("low", "medium", "high")
                or type(result.verified) is not bool
                or any(v is not None and not isinstance(v, str) for v in (result.file, result.unified_diff))
                or not all(isinstance(v, str) for v in (result.uncertainty, result.recommended_fix))
                or result.line is not None and (type(result.line) is not int or result.line < 1)):
            raise ValueError("Invalid analysis value")
        return result


def patch_diff(patch: dict) -> str:
    path = patch["path"]
    def lines(value):
        return [s + "\n" for s in value.splitlines()]
    return "".join(unified_diff(lines(patch["old"]), lines(patch["new"]), "a/" + path, "b/" + path))


def analyze_log(text: str, framework: str = "auto", patch: dict | None = None) -> AnalysisResult | None:
    parsed = parse_failure_log(mask_secrets(text), framework)
    if parsed["passed"]:
        return None
    category = parsed["category"]
    detail = ": ".join(filter(None, (parsed["error_type"], parsed["error_message"])))
    supported = bool(detail and category != "unknown" and len(parsed["failed_tests"]) <= 1)
    guidance = _GUIDANCE.get(category, "Collect the full traceback and rerun the failing test.")
    if category == "unknown":
        if parsed["error_type"] == "KeyError":
            guidance = "Compare the missing key with the keys present in the mapping before lookup."
        elif parsed["error_type"] == "ZeroDivisionError":
            guidance = "Check where the denominator becomes zero and how empty inputs should be handled."
        elif parsed["error_type"] == "ValueError" and "invalid literal for int()" in detail:
            guidance = "Inspect the input to integer conversion for unit suffixes or an unexpected base."
    return AnalysisResult(
        failed_tests=parsed["failed_tests"], file=parsed["file"], line=parsed["line"], category=category,
        root_cause_candidates=[detail] if supported else [],
        evidence=[detail] if detail else [], confidence="medium" if supported else "low",
        uncertainty="The log alone cannot establish the underlying cause." if supported else
                    "Insufficient evidence to isolate a single cause.",
        recommended_fix=guidance,
        unified_diff=mask_secrets(patch_diff(patch)) if patch else None,
        needs_confirmation=["Reproduce the failure and rerun the suite after any change."],
    )
