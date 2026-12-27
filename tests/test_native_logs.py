"""Generate real failure logs from tiny dependency-free projects we control."""
import os
import shutil
import subprocess

import pytest

from triage_agent.parsers import parse_failure_log


@pytest.mark.parametrize("tool", ["go", "cargo"])
def test_native_failure_log(tmp_path, tool):
    executable = shutil.which(tool)
    hosted = os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_OS") == "Linux"
    if not executable:
        if hosted:
            pytest.fail(f"Missing {tool} toolchain on hosted Linux runner")
        pytest.skip(f"No {tool} toolchain")
    env = dict(os.environ, GOPROXY="off", GOTOOLCHAIN="local", GOWORK="off",
               CARGO_NET_OFFLINE="true", CARGO_TERM_COLOR="never", RUST_BACKTRACE="0")
    if tool == "go":
        version = subprocess.run([executable, "version"], cwd=tmp_path, env=env,
                                 capture_output=True, text=True, timeout=10)
        if not hosted and not version.stdout.startswith("go version go"):
            pytest.skip("The go executable is not the Go compiler")
        assert version.stdout.startswith("go version go")
        (tmp_path / "go.mod").write_text("module example.org/demo\n\ngo 1.20\n")
        path, test, line = "calc_test.go", "TestAdd", 4
        (tmp_path / path).write_text(
            'package demo\nimport "testing"\nfunc TestAdd(t *testing.T) {\n'
            '    t.Fatal("got 3 want 4")\n}\n')
        args = ["test", "-count=1", "."]
    else:
        (tmp_path / "Cargo.toml").write_text(
            '[package]\nname="triage_demo"\nversion="0.1.0"\nedition="2021"\n')
        (tmp_path / "src").mkdir()
        path, test, line = "src/lib.rs", "test_add", 3
        (tmp_path / path).write_text(
            "#[test]\nfn test_add() {\n    assert_eq!(1 + 2, 4);\n}\n")
        args = ["test", "--lib", "--offline"]
    proc = subprocess.run([executable, *args], cwd=tmp_path, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    assert proc.returncode != 0
    result = parse_failure_log(proc.stdout)
    assert result["framework"] == tool and not result["passed"]
    assert result["failed_tests"] == [test]
    assert result["file"].replace("\\", "/") == path
    assert result["line"] == line
