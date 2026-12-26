"""Tools the triage agent can call, plus the path-normalisation defect.

pytest runs project code with local permissions. Use trusted repositories only.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ToolError(Exception):
    """Raised when a tool cannot complete; recorded on the tool span as an error."""

    def __init__(self, message: str, error_type: str = "ToolError"):
        super().__init__(message)
        self.error_type = error_type


# --------------------------------------------------------------------------
# Path normalisation: the intentional defect lives here.
# --------------------------------------------------------------------------

def normalize_path_buggy(raw: str, repo_root: Path) -> Path:
    """BUGGY: joins the logged path onto the repo root verbatim.

    CI logs often print absolute paths from the CI runner
    (e.g. ``/home/runner/work/sample_repo/sample_repo/src/calc.py``).
    Joining/using such a path unchanged points outside the local checkout.
    """
    p = raw.strip().replace("\\", "/")
    if p.startswith("/") or os.path.isabs(p):
        return Path(p)
    return repo_root / p


def normalize_path_fixed(raw: str, repo_root: Path) -> Path:
    """FIXED: map absolute / prefixed log paths back into the local checkout.

    Strategy: drop a leading drive/absolute prefix, then try the longest
    suffix of the path that exists under ``repo_root``. Finally, fall back to
    matching by file name if exactly one candidate exists in the repo.
    The result is always confined to ``repo_root`` (no path traversal).
    """
    p = raw.strip().replace("\\", "/")
    p = re.sub(r"^[A-Za-z]:/", "/", p)
    parts = [seg for seg in p.split("/") if seg not in ("", ".")]
    if not parts or ".." in parts or any(c in p for c in "*?[]:\x00"):
        raise ToolError("invalid repository path", "PathOutsideRepo")
    root = repo_root.resolve()
    for i in range(len(parts)):
        suffix = parts[i:]
        cand = root.joinpath(*suffix).resolve()
        if cand.is_file() and root in cand.parents:
            return cand
    if parts:
        matches = [m for m in root.rglob(parts[-1]) if m.is_file() and "__pycache__" not in m.parts]
        if len(matches) == 1:
            return matches[0].resolve() if root in matches[0].resolve().parents else root
    return root  # not a file, so callers report a lookup failure


# --------------------------------------------------------------------------
# Log parsing
# --------------------------------------------------------------------------

_PY_ERRLINE = re.compile(r"^E\s+(?P<exc>[A-Za-z_][\w.]*(?:Error|Exception))(?::\s*(?P<msg>.*))?$")
_PY_FAILED = re.compile(r"^FAILED\s+(?P<test>.+?)(?:\s+-\s+.*)?$")
_RS_PANIC = re.compile(r"panicked at (?P<path>[^\s:]+\.rs):(?P<line>\d+):(?P<col>\d+)")
_RS_FAILED = re.compile(r"^test (?P<test>\S+) \.\.\. FAILED$")


def parse_failure_log(text: str) -> dict[str, Any]:
    """Extract failing tests, error type/message and source frames from a log.

    Supports pytest output and Rust ``cargo test`` output.
    """
    lines = re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines()
    kind = "cargo" if any("panicked at" in ln or ln.startswith("running ") and "test" in ln for ln in lines) and any(
        ln.endswith(".rs") or ".rs:" in ln for ln in lines
    ) else "pytest"
    failed: list[str] = []
    frames: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    if kind == "pytest":
        for ln in lines:
            m = _PY_FAILED.match(ln.strip())
            if m:
                failed.append(m.group("test").replace("\\", "/"))
            m = _PY_ERRLINE.match(ln.strip())
            if m:
                errors.append({"type": m.group("exc"), "message": (m.group("msg") or "").strip()})
            s = ln.strip()
            m = re.match(r"^(?P<path>\S+\.py):(?P<line>\d+):(?: (?P<exc>\w+))?$", s)
            if m:
                frames.append({"path": m.group("path"), "line": int(m.group("line")), "in_test": m.group("path").replace("\\", "/").split("/")[-1].startswith("test_")})
    else:
        for ln in lines:
            m = _RS_FAILED.match(ln.strip())
            if m:
                failed.append(m.group("test"))
            m = _RS_PANIC.search(ln)
            if m:
                frames.append({"path": m.group("path"), "line": int(m.group("line")), "in_test": False})
        for i, ln in enumerate(lines):
            if "panicked at" in ln and i + 1 < len(lines):
                errors.append({"type": "panic", "message": lines[i + 1].strip()})
    source_frames = [f for f in frames if not f["in_test"]]
    candidates = source_frames or frames
    target = candidates[-1] if len(failed) <= 1 and candidates else None
    return {
        "kind": kind,
        "failed_tests": failed,
        "errors": errors,
        "frames": frames,
        "target": target,
    }


# --------------------------------------------------------------------------
# Tool implementations
# --------------------------------------------------------------------------

@dataclass
class ToolStats:
    calls: dict[str, int] = field(default_factory=dict)
    errors: int = 0
    file_reads: int = 0

    def bump(self, name: str) -> None:
        self.calls[name] = self.calls.get(name, 0) + 1


class Toolbox:
    def __init__(self, repo_root: Path, log_path: Path, scenario: str = "fixed"):
        if scenario not in ("buggy", "fixed"):
            raise ValueError("scenario must be 'buggy' or 'fixed'")
        self.repo_root = Path(repo_root).resolve()
        self.log_path = Path(log_path)
        self.scenario = scenario
        self.stats = ToolStats()

    # -- individual tools ---------------------------------------------------
    def read_failure_log(self, path: str | None = None) -> dict[str, Any]:
        lp = self.log_path
        if path and path != lp.name and Path(path).resolve() != lp.resolve():
            raise ToolError("only the configured log may be read", "PathOutsideLog")
        text = lp.read_text(encoding="utf-8", errors="replace")
        self.stats.file_reads += 1
        return {"log_path": str(lp.name), "log": text}

    def parse_log(self, log: str) -> dict[str, Any]:
        return parse_failure_log(log)

    def read_source(self, path: str, context: int = 3, line: int | None = None) -> dict[str, Any]:
        normalizer = normalize_path_buggy if self.scenario == "buggy" else normalize_path_fixed
        resolved = normalizer(path, self.repo_root)
        root = self.repo_root
        if not resolved.is_file():
            raise ToolError(f"file not found: {path!r} (resolved to {resolved})", "FileNotFound")
        rp = resolved.resolve()
        if root != rp and root not in rp.parents:
            raise ToolError(f"path escapes repository: {path!r}", "PathOutsideRepo")
        self.stats.file_reads += 1
        if rp.suffix not in {".py", ".rs"}:
            raise ToolError("expected Python or Rust source", "UnsupportedSource")
        lines = rp.read_text(encoding="utf-8").splitlines()
        start, end = 1, min(len(lines), 200)
        if line is not None:
            if type(line) is not int or not 1 <= line <= len(lines) or type(context) is not int or not 0 <= context <= 50:
                raise ToolError("invalid source range", "InvalidRange")
            start, end = max(1, line - context), min(len(lines), line + context)
        window = lines[start - 1:end]
        return {
            "requested_path": path,
            "resolved_path": rp.relative_to(root).as_posix(),
            "line_count": len(lines),
            "source": "\n".join(f"{i + 1:4d}| {ln}" for i, ln in enumerate(window, start - 1)),
            "start_line": start,
            "raw_lines": window,
        }

    def verify_patch(self, patch: Any) -> dict[str, Any]:
        """Compare the logged failure with fresh, independent pytest runs."""
        out = {"passed": False, "patch_proposed": patch is not None}
        if patch is None:
            return {**out, "reason": "agent proposed no patch"}
        logged = self.parse_log(self.read_failure_log()["log"])
        expected = logged["failed_tests"]
        if logged["kind"] != "pytest" or len(expected) != 1:
            return {**out, "reason": "need exactly one logged pytest failure"}
        before = self.run_tests()
        out["baseline"] = before
        if before.get("exit_code") != 1 or expected[0] not in before.get("failed_tests", []):
            return {**out, "reason": before.get("reason", "logged test failure not reproduced")}
        after = self.run_tests(patch)
        reproduced = expected[0] in after.get("passed_tests", [])
        if after["passed"] and not reproduced:
            after["reason"] = "original test did not pass explicitly"
        return {**out, **after, "passed": bool(after["passed"] and after["applied"] and reproduced)}

    def run_tests(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        """Deterministic verification: copy repo to a temp dir, optionally apply
        a single-line replacement patch, run pytest, return the outcome."""
        with tempfile.TemporaryDirectory(prefix="triage-verify-") as tmp:
            work = Path(tmp) / "repo"
            def ignore(directory, names):
                return [n for n in names if n in {".git", ".venv", "__pycache__", ".pytest_cache", ".env"}
                        or (Path(directory) / n).is_symlink()]

            shutil.copytree(self.repo_root, work, ignore=ignore)
            applied = False
            if patch is not None:
                if not isinstance(patch, dict) or not all(isinstance(patch.get(k), str) for k in ("path", "old", "new")):
                    return {"passed": False, "applied": False, "reason": "invalid patch structure"}
                try:
                    target = normalize_path_fixed(patch["path"], work)
                except ToolError as exc:
                    return {"passed": False, "applied": False, "reason": str(exc)}
                if (target.suffix != ".py" or target.name.startswith("test_") or target.name.endswith("_test.py")
                        or target.name == "conftest.py" or {"test", "tests"} & set(target.relative_to(work).parts)
                        or not patch["old"].strip() or patch["old"] == patch["new"]
                        or any(c in patch[k] for c in "\r\n\x00" for k in ("old", "new"))):
                    return {"passed": False, "applied": False, "reason": "expected a single-line source change"}
                if not target.is_file():
                    return {"passed": False, "applied": False, "reason": f"patch target not found: {patch['path']}"}
                src = target.read_text(encoding="utf-8")
                old = patch["old"]
                if src.count(old) != 1:
                    return {"passed": False, "applied": False, "reason": f"patch 'old' text occurs {src.count(old)} times"}
                target.write_text(src.replace(old, patch["new"], 1), encoding="utf-8")
                applied = True
            env = {k: v for k, v in os.environ.items()
                   if k.upper() not in {"OPENAI_API_KEY", "SENTRY_DSN", "PYTEST_ADDOPTS"}}
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-rfp", "-vv", "--color=no", "-p", "no:cacheprovider"],
                    cwd=work, capture_output=True, text=True, timeout=120, env=env,
                    encoding="utf-8", errors="replace",
                )
            except subprocess.TimeoutExpired:
                return {"passed": False, "applied": applied, "reason": "pytest timed out"}
            tail = (proc.stdout.strip().splitlines() or [""])[-1]
            passed = [ln[7:].strip().replace("\\", "/") for ln in proc.stdout.splitlines()
                      if ln.startswith("PASSED ")]
            return {"passed": proc.returncode == 0, "applied": applied, "summary": tail,
                    "exit_code": proc.returncode, "passed_tests": passed,
                    "failed_tests": parse_failure_log(proc.stdout)["failed_tests"]}

    # -- dispatch -----------------------------------------------------------
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.stats.bump(name)
        fn = {
            "read_failure_log": lambda: self.read_failure_log(args.get("path")),
            "parse_failure_log": lambda: self.parse_log(args["log"]),
            "read_source": lambda: self.read_source(args["path"], args.get("context", 3), args.get("line")),
            "run_tests": lambda: self.run_tests(args.get("patch")),
        }.get(name)
        if fn is None:
            self.stats.errors += 1
            raise ToolError(f"unknown tool: {name}", "UnknownTool")
        try:
            return fn()
        except ToolError:
            self.stats.errors += 1
            raise
        except Exception as exc:  # malformed args etc.
            self.stats.errors += 1
            raise ToolError(f"{type(exc).__name__}: {exc}", type(exc).__name__) from exc


TOOL_DEFINITIONS = [
    {"name": "read_failure_log", "description": "Read the test failure log file.", "parameters": {}},
    {"name": "parse_failure_log", "description": "Parse pytest/cargo test output into failed tests, errors and frames.", "parameters": {"log": "log text"}},
    {"name": "read_source", "description": "Read a source file referenced by the failure, resolved inside the repo.", "parameters": {"path": "path as printed in the log", "line": "1-based failure line", "context": "0 to 50"}},
    {"name": "run_tests", "description": "Run the repository's pytest suite, optionally after applying a one-line patch.", "parameters": {"patch": "optional {path, old, new}"}},
]
