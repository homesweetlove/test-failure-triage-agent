"""Tools the triage agent can call, plus the path-normalisation defect.

pytest runs project code with local permissions. Use trusted repositories only.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .redaction import mask_secrets
from .verification import VerificationPolicy, run_in_copy, verification_pipeline, isolation_status


class ToolError(Exception):
    """Raised when a tool cannot complete; recorded on the tool span as an error."""

    def __init__(self, message: str, error_type: str = "ToolError"):
        super().__init__(mask_secrets(message))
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
_PY_FAILED = re.compile(r"^FAILED\s+(?P<test>.+?)(?:(?<!\s)\s+-\s+.*)?$")
_RS_PANIC = re.compile(r"panicked at (?P<path>[^\s:]+\.rs):(?P<line>[1-9]\d{0,8}):(?P<col>\d+)")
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
            m = re.match(r"^(?P<path>\S+\.py):(?P<line>[1-9]\d{0,8}):(?: (?P<exc>\w+))?$", s)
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
    failed = list(dict.fromkeys(failed))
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


def _read_file(path: Path, *, log=False) -> str:
    if not path.is_file():
        raise ToolError("expected a regular file")
    with path.open("rb") as stream:
        data = stream.read(2_097_153)
    if len(data) > 2_097_152:
        raise ToolError("file exceeds 2 MiB limit", "FileTooLarge")
    if not log and b"\0" in data:
        raise ToolError("binary source", "UnsupportedSource")
    try:
        return data.decode("utf-8-sig", errors="replace" if log else "strict")
    except UnicodeDecodeError:
        raise ToolError("expected UTF-8 source", "UnsupportedSource") from None


class Toolbox:
    def __init__(self, repo_root: Path, log_path: Path, scenario: str = "fixed", *,
                 policy: VerificationPolicy | None = None):
        self.policy = policy or VerificationPolicy()
        self.attempts = 0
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
        text = _read_file(lp, log=True)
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
        lines = _read_file(rp).splitlines()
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
        if patch is None:
            return dict(passed=False, verified=False, patch_proposed=False,
                        reason="agent proposed no patch", **isolation_status(self.policy))
        return dict(verification_pipeline(self, [patch]), patch_proposed=True)

    def run_tests(self, patch=None, *, target=None):
        if patch is not None:
            if self.attempts >= self.policy.max_attempts:
                return dict(passed=False, applied=False, reason="fix attempt limit reached",
                            **isolation_status(self.policy))
            self.attempts += 1
        return run_in_copy(self.repo_root, self.policy, patch, target)

    # -- dispatch -----------------------------------------------------------
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.stats.bump(name)
        fn = {
            "read_failure_log": lambda: self.read_failure_log(args.get("path")),
            "parse_failure_log": lambda: self.parse_log(args["log"]),
            "read_source": lambda: self.read_source(args["path"], args.get("context", 3), args.get("line")),
            "run_tests": lambda: self.verify_patch(args["patch"]) if args.get("patch") is not None else self.run_tests(),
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
