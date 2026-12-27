"""Run paired, generated Python suites in disposable directories. No external services."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from triage_agent.analysis import analyze_log

# Each scenario also runs with a single assertion deliberately broken.
SCENARIOS = {
    "plain": "pass",
    "exception": "with self.assertRaises(TypeError): int(None)",
    "warning": "warnings.warn('Deprecated test helper', UserWarning)",
    "message": "print('Handled ValueError: invalid sample')",
    "stderr": "print('Handled timeout while retrying', file=sys.stderr)",
}
MODES = {"pytest": [[], ["-q"], ["-v"], ["-s"], ["-q", "-s"]],
         "unittest": [[], ["-q"], ["-v"], ["-b"], ["-v", "-b"]]}


def run(output):
    rows = []
    for framework, options in MODES.items():
        for name, statement in SCENARIOS.items():
            for flags in options:
                for broken in (False, True):
                    with tempfile.TemporaryDirectory() as tmp:
                        source = ("import sys, unittest, warnings\n\n"
                                  "class Sample(unittest.TestCase):\n"
                                  f"    def test_{name}(self):\n"
                                  f"        {statement}\n"
                                  f"        self.assertEqual(2 + 2, {5 if broken else 4})\n")
                        Path(tmp, "test_control.py").write_text(source, encoding="utf-8")
                        args = (["discover", *flags, "-s", ".", "-p", "test_control.py"]
                                if framework == "unittest" else [*flags, "test_control.py"])
                        cmd = [sys.executable, "-I", "-m", framework, *args]
                        proc = subprocess.run(cmd, cwd=tmp, text=True, stdout=subprocess.PIPE,
                                              stderr=subprocess.STDOUT, timeout=30,
                                              env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                                                   "PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": ""})
                        summary = ("Ran 1 test" if framework == "unittest" else
                                   ("1 failed" if broken else "1 passed"))
                        if (proc.returncode != int(broken) or summary not in proc.stdout
                                or (broken and "AssertionError" not in proc.stdout)):
                            raise RuntimeError(f"Unexpected {framework} outcome: {proc.stdout[-500:]}")
                        result = analyze_log(proc.stdout)
                        rows.append(dict(framework=framework, scenario=name, flags=flags,
                                         exit_code=proc.returncode, detected=result is not None,
                                         category=result.category if result else None))
    fp = sum(r["detected"] and not r["exit_code"] for r in rows)
    fn = sum(not r["detected"] and r["exit_code"] for r in rows)
    output.write_text(json.dumps(dict(python=sys.version.split()[0], false_positives=fp,
                                      false_negatives=fn, cases=rows), indent=2)+"\n", encoding="utf-8")
    print(f"{len(rows)} runs, {fp} false positives, {fn} false negatives")
    return int(bool(fp or fn))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    sys.exit(run(parser.parse_args().out))
