"""Trusted-local pytest verification. Temporary copies provide rollback only."""
from __future__ import annotations

import ast
import difflib
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .analysis import analyze_log
from .redaction import mask_secrets


@dataclass(frozen=True)
class VerificationPolicy:
    trusted_local: bool = False
    max_files: int = 3
    max_changed_lines: int = 200
    max_attempts: int = 3
    timeout: float = 120
    bwrap: bool = False

    def __post_init__(self):
        if type(self.bwrap) is not bool or (self.bwrap and self.trusted_local):
            raise ValueError("Choose one execution mode")
        for limit in (self.max_files, self.max_changed_lines, self.max_attempts):
            if type(limit) is not int or limit < 0:
                raise ValueError("Expected nonnegative integer limits")
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("Expected a positive timeout")


def detect_sandbox():
    return next((name for name in ("bwrap", "firejail", "docker") if shutil.which(name)), None)


def isolation_status(policy):
    # Discovery alone does not establish a usable or enforced sandbox.
    return dict(analysis_only=policy.trusted_local is not True and not policy.bwrap, sandbox_detected=detect_sandbox(),
                sandboxed=False, network_isolated=False)


def _protected(source):
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.lower().startswith(("test", "pytest_")):
                return True
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name.lower().startswith(("assert", "skip", "xfail", "expectedfailure")):
                return True
    return False


def _apply(work, patch, policy):
    from .tools import normalize_path_fixed

    edits = patch if isinstance(patch, list) else [patch]
    if not edits:
        raise ValueError("empty patch")
    originals, updates = {}, {}
    for edit in edits:
        if not isinstance(edit, dict) or not all(isinstance(edit.get(k), str) for k in ("path", "old", "new")):
            raise ValueError("invalid patch structure")
        target = normalize_path_fixed(edit["path"], work)
        parts = target.relative_to(work).as_posix().lower().split("/")
        if (not target.is_file() or target.suffix != ".py" or {"test", "tests"} & set(parts)
                or parts[-1].startswith("test") or parts[-1].endswith("_test.py")
                or parts[-1] == "conftest.py"):
            raise ValueError("expected a non-test Python source file")
        if target not in originals:
            if len(originals) >= policy.max_files:
                raise ValueError("file limit exceeded")
            originals[target] = updates[target] = target.read_text(encoding="utf-8")
        old, new = edit["old"], edit["new"]
        if (not old.strip() or old == new or any(c in old + new for c in "\r\n\x00")
                or updates[target].count(old) != 1):
            raise ValueError("expected a unique single-line replacement")
        updates[target] = updates[target].replace(old, new, 1)

    changed = 0
    for path, source in updates.items():
        original = originals[path]
        if original == source:
            raise ValueError("empty change")
        diff = list(difflib.unified_diff(original.splitlines(), source.splitlines(), n=0))[2:]
        changed += sum(line.startswith(("+", "-")) for line in diff)
        if changed > policy.max_changed_lines:
            raise ValueError("changed line limit exceeded")
        # Reject the entire file to cover edits to control flow around assertions.
        if _protected(original) or _protected(source) or re.search(
                r"\b(?:skip\w*|xfail|expectedfailure)\b",
                "\n".join(line for line in diff if line.startswith("+")), re.I):
            raise ValueError("protected tests, assertions or skip markers")
    for path, source in updates.items():
        path.write_text(source, encoding="utf-8")


def _ignore(directory, names):
    return [n for n in names if n in {".git", ".venv", "__pycache__", ".pytest_cache", ".env"}
            or n.startswith(".env.") or (Path(directory) / n).is_symlink()]


def _wrap(work, command):
    binary = shutil.which("bwrap")
    if not binary:
        raise ValueError("bwrap unavailable, refusing local fallback")
    args = [binary, "--unshare-all", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    roots = {"/usr", "/lib", "/lib64", "/bin", sys.base_prefix, sys.prefix}
    for root in sorted(roots):
        if Path(root).resolve() == Path("/"):
            raise ValueError("Unsafe runtime prefix")
        if Path(root).is_dir():
            args.extend(["--ro-bind", root, root])
    # No shell. The marker distinguishes setup failure from pytest exit code 1.
    bootstrap = ("import sys,runpy; print('TRIAGE_BWRAP_READY',flush=True); "
                 "sys.path.insert(0,'/work'); runpy.run_module('pytest',run_name='__main__')")
    return args + ["--bind", str(work), "/work", "--chdir", "/work", "--",
                   sys.executable, "-I", "-c", bootstrap, *command[3:]]


def _pytest(work, timeout, target=None, *, bwrap=False):
    from .tools import parse_failure_log

    env = {k: v for k, v in os.environ.items() if k.upper() in
           {"PATH", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL", "PATHEXT"}}
    env.update(HOME=str(work.parent), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    command = [sys.executable, "-m", "pytest", "-q", "-rfp", "-vv", "--color=no", "-p", "no:cacheprovider"]
    if target:
        path = target.split("::", 1)[0].replace("\\", "/")
        if (not path or path.startswith(("/", "-", "@")) or ".." in path.split("/")
                or re.search(r"[:;&|`$<>\x00-\x1f]", path)
                or not (work / path).resolve().is_relative_to(work.resolve())):
            return dict(passed=False, reason="unsafe test target")
        command.extend(["--", target])
    if bwrap:
        command = _wrap(work, command)
        env = dict(PATH="/usr/bin:/bin", HOME="/tmp", LANG="C.UTF-8", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    try:
        with tempfile.TemporaryFile() as output:
            proc = subprocess.run(command, cwd=work, stdout=output, stderr=subprocess.DEVNULL,
                                  timeout=timeout, env=env)
            output.seek(0)
            data = output.read(2_097_153)
            if len(data) > 2_097_152:
                return dict(passed=False, reason="pytest output exceeds 2 MiB limit")
            stdout = data.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return dict(passed=False, reason="pytest timed out")
    lines = stdout.splitlines()
    if bwrap and (not lines or lines.pop(0) != "TRIAGE_BWRAP_READY"):
        return dict(passed=False, reason="bwrap setup failed, refusing local fallback")
    passed = [s[7:].strip().replace("\\", "/") for s in lines if s.startswith("PASSED ")]
    return dict(passed=proc.returncode == 0, exit_code=proc.returncode,
                sandboxed=bwrap, network_isolated=bwrap,
                summary=mask_secrets((lines or [""])[-1]), passed_tests=passed,
                failed_tests=parse_failure_log(stdout)["failed_tests"])


def run_in_copy(repo, policy, patch=None, target=None):
    from .tools import ToolError

    out = dict(passed=False, applied=False, **isolation_status(policy))
    if out["analysis_only"]:
        return dict(out, reason="No enforced sandbox. Trusted local execution requires explicit opt-in.")
    try:
        with tempfile.TemporaryDirectory(prefix="triage-verify-") as tmp:
            work = Path(tmp) / "repo"
            if Path(repo).resolve() in work.resolve().parents:
                return dict(out, reason="temporary directory inside repository")
            shutil.copytree(repo, work, ignore=_ignore)
            if patch is not None:
                _apply(work, patch, policy)
                out["applied"] = True
            if target:
                focused = _pytest(work, policy.timeout, target, bwrap=policy.bwrap)
                out["focused"] = focused
                if not focused["passed"] or target not in focused["passed_tests"]:
                    return dict(out, reason=focused.get("reason", "target did not explicitly pass"))
            return dict(out, **_pytest(work, policy.timeout, bwrap=policy.bwrap))
    except (ToolError, ValueError, SyntaxError, OSError, RecursionError) as exc:
        return dict(out, reason=mask_secrets(str(exc)))


def verification_pipeline(box, proposals):
    """Consume candidate patches lazily after reproducing the logged failure."""
    policy = box.policy
    log = box.read_failure_log()["log"]
    out = dict(passed=False, verified=False, applied=False, attempts=0, **isolation_status(policy))
    before = box.run_tests()
    out["baseline"] = before
    logged = box.parse_log(log)
    analysis = analyze_log(log)
    out["analysis"] = analysis.to_dict() if analysis else None
    if out["analysis_only"] or "reason" in before:
        return dict(out, reason=before["reason"])
    expected = logged["failed_tests"]
    if logged["kind"] != "pytest" or len(expected) != 1:
        return dict(out, reason="need exactly one logged pytest failure")
    target = expected[0]
    path = Path(target.split("::")[0])
    if (before.get("exit_code") != 1 or target not in before.get("failed_tests", [])
            or path.is_absolute() or ".." in path.parts or target.startswith(("-", "@")) or "::" not in target):
        return dict(out, reason="logged test failure not reproduced or unsafe test ID")
    required = set(before.get("passed_tests", [])) | set(before["failed_tests"])
    # A proposer can use the analysis to produce a lazy sequence of candidates.
    candidates = iter(proposals(analysis) if callable(proposals) else proposals)
    report = dict(out, reason="fix attempt limit reached")
    for attempt in range(1, policy.max_attempts - box.attempts + 1):
        patch = next(candidates, None)
        if patch is None:
            if attempt == 1:
                report["reason"] = "no proposals"
            break
        after = box.run_tests(patch, target=target)
        missing = sorted(required.difference(after.get("passed_tests", [])))
        verified = bool(after["passed"] and after["applied"] and not missing)
        report = {**out, **after, "attempts": attempt, "missing_tests": missing,
                  "verified": verified, "passed": verified}
        if verified:
            break
        report.setdefault("reason", "regression suite failed or tests missing")
    return report
