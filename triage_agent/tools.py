"""Tools the triage agent can call, plus the path-normalisation defect.

The agent never executes arbitrary commands: ``run_tests`` only runs pytest
inside the configured sample repository.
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
    if os.path.isabs(p):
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
    root = repo_root.resolve()
    for i in range(len(parts)):
        suffix = parts[i:]
        if ".." in suffix:
            continue
        cand = root.joinpath(*suffix).resolve()
        if cand.is_file() and root in cand.parents:
            return cand
    if parts:
        matches = [m for m in root.rglob(parts[-1]) if m.is_file() and "__pycache__" not in m.parts]
        if len(matches) == 1:
            return matches[0]
    # Nothing matched: return the plain join so the caller reports not-found.
    return root.joinpath(*[s for s in parts if s != ".."]) if parts else root


# --------------------------------------------------------------------------
# Log parsing
# --------------------------------------------------------------------------

_PY_FRAME = re.compile(r"^(?P<path>[^\s:][^:]*?\.py):(?P<line>\d+): (?P<exc>[A-Za-z_][\w.]*(?:Error|Exception|Failure))\s*$|^(?P<path2>[^\s:][^:]*?\.py):(?P<line2>\d+):\s*$")
_PY_ERRLINE = re.compile(r"^E\s+(?P<exc>[A-Za-z_][\w.]*(?:Error|Exception))(?::\s*(?P<msg>.*))?$")
_PY_FAILED = re.compile(r"^FAILED\s+(?P<test>\S+)(?:\s+-\s+(?P<reason>.*))?$")
_RS_PANIC = re.compile(r"panicked at (?P<path>[^\s:]+\.rs):(?P<line>\d+):(?P<col>\d+)")
_RS_FAILED = re.compile(r"^test (?P<test>\S+) \.\.\. FAILED$")


def parse_failure_log(text: str) -> dict[str, Any]:
    """Extract failing tests, error type/message and source frames from a log.

    Supports pytest output and Rust ``cargo test`` output.
    """
    lines = text.splitlines()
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
                failed.append(m.group("test"))
            m = _PY_ERRLINE.match(ln.strip())
            if m:
                errors.append({"type": m.group("exc"), "message": (m.group("msg") or "").strip()})
            s = ln.strip()
            m = re.match(r"^(?P<path>\S+\.py):(?P<line>\d+):(?: (?P<exc>\w+))?$", s)
            if m:
                frames.append({"path": m.group("path"), "line": int(m.group("line")), "in_test": m.group("path").split("/")[-1].startswith("test_")})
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
    target = (source_frames or frames or [None])[-1]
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
        lp = Path(path) if path else self.log_path
        if not lp.is_file():
            lp = self.log_path
        text = lp.read_text()
        self.stats.file_reads += 1
        return {"log_path": str(lp.name), "log": text}

    def parse_log(self, log: str) -> dict[str, Any]:
        return parse_failure_log(log)

    def read_source(self, path: str, context: int = 3) -> dict[str, Any]:
        normalizer = normalize_path_buggy if self.scenario == "buggy" else normalize_path_fixed
        resolved = normalizer(path, self.repo_root)
        root = self.repo_root
        if not resolved.is_file():
            raise ToolError(f"file not found: {path!r} (resolved to {resolved})", "FileNotFound")
        rp = resolved.resolve()
        if root != rp and root not in rp.parents:
            raise ToolError(f"path escapes repository: {path!r}", "PathOutsideRepo")
        self.stats.file_reads += 1
        lines = rp.read_text().splitlines()
        return {
            "requested_path": path,
            "resolved_path": str(rp.relative_to(root)),
            "line_count": len(lines),
            "source": "\n".join(f"{i + 1:4d}| {ln}" for i, ln in enumerate(lines)),
            "raw_lines": lines,
        }

    def run_tests(self, patch: dict[str, Any] | None = None) -> dict[str, Any]:
        """Deterministic verification: copy repo to a temp dir, optionally apply
        a single-line replacement patch, run pytest, return the outcome."""
        with tempfile.TemporaryDirectory(prefix="triage-verify-") as tmp:
            work = Path(tmp) / "repo"
            shutil.copytree(self.repo_root, work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            applied = False
            if patch:
                target = normalize_path_fixed(patch["path"], work)
                if not target.is_file():
                    return {"passed": False, "applied": False, "reason": f"patch target not found: {patch['path']}"}
                src = target.read_text()
                old = patch["old"]
                if src.count(old) != 1:
                    return {"passed": False, "applied": False, "reason": f"patch 'old' text occurs {src.count(old)} times"}
                target.write_text(src.replace(old, patch["new"], 1))
                applied = True
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                cwd=work, capture_output=True, text=True, timeout=120,
            )
            tail = (proc.stdout.strip().splitlines() or [""])[-1]
            return {"passed": proc.returncode == 0, "applied": applied, "summary": tail, "exit_code": proc.returncode}

    # -- dispatch -----------------------------------------------------------
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.stats.bump(name)
        fn = {
            "read_failure_log": lambda: self.read_failure_log(args.get("path")),
            "parse_failure_log": lambda: self.parse_log(args["log"]),
            "read_source": lambda: self.read_source(args["path"]),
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
    {"name": "read_failure_log", "description": "Read the test failure log file.", "parameters": {"path": "optional log path"}},
    {"name": "parse_failure_log", "description": "Parse pytest/cargo test output into failed tests, errors and frames.", "parameters": {"log": "log text"}},
    {"name": "read_source", "description": "Read a source file referenced by the failure, resolved inside the repo.", "parameters": {"path": "path as printed in the log"}},
    {"name": "run_tests", "description": "Run the repository's pytest suite, optionally after applying a one-line patch.", "parameters": {"patch": "optional {path, old, new}"}},
]
