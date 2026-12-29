"""Generate only hard-coded, isolated sample tests. Do not execute model output."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
# Setup, failing statement, corrected statement, target, minimum diagnostic concept.
PAIRS = [
    ("port = '80'", "assert port + 1 == 81", "assert int(port) + 1 == 81",
     "type_mismatch", "Text port added to integer. Inspect port type or convert before addition."),
    ("names = ['Ann', 'Bo']", "assert names[2] == 'Bo'", "assert names[1] == 'Bo'",
     "index_error", "Index 2 exceeds the two-name list. Check its length or select index 1."),
    ("user = None", "assert user.get('name') == 'Ann'", "assert (user or {'name': 'Ann'}).get('name') == 'Ann'",
     "null_reference", "get called on None. Check user initialization or missing-user handling."),
    ("items = [2, 3]", "assert sum(items) == 6", "assert sum(items) == 5",
     "assertion_failure", "Sum is 5, expectation is 6. Inspect the fixture numbers or expected sum."),
    ("config = {'retries': 3}", "assert config['retry'] == 3", "assert config['retries'] == 3",
     "unknown", "Wrong lookup key. Compare retry with retries in config."),
    ("total, count = 9, 0", "assert total / count == 3", "assert total / 3 == 3",
     "unknown", "Zero divisor. Check count or add explicit handling of empty inputs."),
    ("import math", "from math import squareroot", "from math import sqrt",
     "import_error", "math has no squareroot export. Inspect the name or use sqrt."),
    ("elapsed, limit = 8, 5", "if elapsed > limit: raise TimeoutError('request exceeded 5s')",
     "if elapsed > 10: raise TimeoutError('request exceeded 10s')",
     "timeout", "Elapsed time exceeds configured limit. Inspect simulated duration or threshold."),
    ("text = '12ms'", "assert int(text) == 12", "assert int(text.removesuffix('ms')) == 12",
     "unknown", "Numeric conversion includes a unit suffix. Inspect text or strip ms."),
    ("payload = {'name': None}", "assert payload['name'].upper() == 'BO'",
     "assert (payload['name'] or 'Bo').upper() == 'BO'",
     "null_reference", "upper called on a null name. Check the field or handle the absent value."),
]
PUBLIC = {
    "go": "Timeout waiting for the test condition and possible flakiness. Check the wait or timeout.",
    "js": "UTC hour differs from expectation. Inspect offset handling or the expected hour.",
    "py": "Final clear assertion returns 20 instead of 10. Check queue state or expected count.",
    "rs": "Proxy lookup returns None instead of the expected proxy. Check environment or fallback handling.",
    "ts": "Client is undefined when reading request. Check client setup or initialization order.",
}


def run_pair(index, setup, statement, broken):
    with tempfile.TemporaryDirectory() as folder:
        code = f"def test_case_{index}():\n    {setup}\n    {statement}\n"
        Path(folder, "test_case.py").write_text(code, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-I", "-m", "pytest", "-q", "--tb=short",
                               "--color=no", "test_case.py"], cwd=folder, timeout=30,
                              env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                                   "PYTEST_ADDOPTS": "", "PYTEST_PLUGINS": ""},
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode != int(broken) or ("1 failed" if broken else "1 passed") not in proc.stdout:
            raise RuntimeError(f"Unexpected fixture outcome for {index}")
        return code + "\n" + re.sub(r"in [0-9.]+s", "in <time>", proc.stdout)


def generate():
    rows = []
    for i, (setup, bad, good, target, rubric) in enumerate(PAIRS, 1):
        log = run_pair(i, setup, bad, True)
        run_pair(i, setup, good, False)
        rows.append(dict(id=f"py-{i:02}", log=log, target=target, rubric=rubric))
    path = ROOT / "benchmark_real/holdout2/cases.json"
    data = {c["id"]: c for c in json.loads(path.read_text(encoding="utf8"))}
    for lang, rubric in PUBLIC.items():
        c = data[f"holdout2-{lang}-004"]
        rows.append(dict(id=c["id"], log=c["log"], target=c["expected"]["category"], rubric=rubric))
    return rows
