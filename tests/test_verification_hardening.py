import subprocess
from pathlib import Path

import pytest

from triage_agent.tools import Toolbox
from triage_agent.verification import VerificationPolicy, verification_pipeline


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "calc.py").write_text("value = 1\nother = 4\n")
    (root / "test_calc.py").write_text(
        "import calc\ndef test_value(): assert calc.value == 2\ndef test_other(): assert calc.other == 4\n")
    (tmp_path / "log").write_text("FAILED test_calc.py::test_value - AssertionError\n")
    return root


def box(repo, **options):
    return Toolbox(repo, repo.parent / "log", policy=VerificationPolicy(trusted_local=True, **options))


def edit(old="value = 1", new="value = 2", path="calc.py"):
    return dict(path=path, old=old, new=new)


@pytest.mark.parametrize("binary", [None, "/usr/bin/bwrap"])
def test_detection_is_not_isolation(repo, monkeypatch, binary):
    monkeypatch.setattr("shutil.which", lambda name: binary)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("executed repository"))
    tb = Toolbox(repo, repo.parent / "log")
    for result in (tb.run_tests(), tb.verify_patch(edit()), tb.call("run_tests", {"patch": edit()})):
        assert result["analysis_only"] and not result["passed"]
        assert not result["sandboxed"] and not result["network_isolated"]
        assert bool(result["sandbox_detected"]) == bool(binary)


@pytest.mark.parametrize("patch", [
    edit("assert calc.value == 2", "pass", "test_calc.py"),
    edit("assert calc.value == 2", "assert True", "test_calc.py"),
    edit(new="pytest.mark.skip(reason='ignore')"),
    edit(new="pytest.xfail('ignore')"),
    edit(new="unittest.skipIf(True, 'ignore')"),
    edit(new="pytestmark = pytest.mark.xfail"),
    edit(new="assert True"),
    edit("assert value == 1", "pass", "helper.py"),
    edit("== 1", "!= 3", "helper.py"),
    edit("value = 1", "value = 2", "helper.py"),
])
def test_protected_changes(repo, patch):
    (repo / "helper.py").write_text("value = 1\nassert value == 1\n")
    assert not box(repo).run_tests(patch)["applied"]


def test_size_limits(repo):
    changes = []
    for i in range(4):
        name = f"calc{i}.py"
        (repo / name).write_text("value = 1\n")
        changes.append(edit(path=name))
    assert "file limit" in box(repo).run_tests(changes)["reason"]
    assert "line limit" in box(repo, max_changed_lines=3).run_tests(changes[:2])["reason"]


def test_focused_success_regression_failure_and_rollback(repo):
    tb = box(repo)
    result = tb.verify_patch([edit(), edit("other = 4", "other = 3")])
    assert result["focused"]["passed"]
    assert not result["verified"] and not result["passed"]
    assert result["missing_tests"] == ["test_calc.py::test_other"]
    assert (repo / "calc.py").read_text() == "value = 1\nother = 4\n"


def test_attempts_and_clean_retry(repo):
    def propose(analysis):
        assert analysis.category == "assertion_failure"
        yield edit(new="value = 7")
        yield edit()
        pytest.fail("unnecessary attempt")
    result = verification_pipeline(box(repo), propose)
    assert result["verified"] and result["attempts"] == 2
    assert (repo / "calc.py").read_text().startswith("value = 1")
    tb = box(repo)
    result = verification_pipeline(tb, [edit(new="pass")] * 3 + [edit()])
    assert not result["verified"] and result["attempts"] == 3
    assert "limit" in tb.run_tests(edit())["reason"]


def test_environment_timeout_and_cleanup(repo, monkeypatch):
    names = ["X_KEY", "Y_TOKEN", "z_secret", "PYTEST_ADDOPTS", "SENTRY_DSN", "PYTHONPATH"]
    for name in names:
        monkeypatch.setenv(name, "private")
    copies = []

    def run(args, *, cwd, timeout, env, **kwargs):
        assert not set(names).intersection(env)
        assert cwd != repo and timeout == 2
        copies.append(cwd)
        raise subprocess.TimeoutExpired(args, timeout)

    monkeypatch.setattr(subprocess, "run", run)
    assert box(repo, timeout=2).run_tests(edit())["reason"] == "pytest timed out"
    assert copies and not Path(copies[0]).exists()


def test_bwrap_missing_never_runs_local(repo, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("local fallback"))
    tb = Toolbox(repo, repo.parent / "log", policy=VerificationPolicy(bwrap=True))
    result = tb.verify_patch(edit())
    assert not result["verified"] and not result["sandboxed"]
    assert "bwrap" in result["reason"]


def test_bwrap_failure_never_retries_locally(repo, monkeypatch):
    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/bwrap")
    monkeypatch.setattr(subprocess, "run", fail)
    tb = Toolbox(repo, repo.parent / "log", policy=VerificationPolicy(bwrap=True))
    result = tb.verify_patch(edit())
    assert not result["verified"] and not result["network_isolated"]
    assert len(calls) == 1 and calls[0][0] == "/usr/bin/bwrap"
    assert "--unshare-all" in calls[0] and "--die-with-parent" in calls[0]
    assert "--share-net" not in calls[0]


def test_conflicting_modes():
    with pytest.raises(ValueError):
        VerificationPolicy(bwrap=True, trusted_local=True)
