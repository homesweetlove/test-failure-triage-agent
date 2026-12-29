"""Bundle the read-only parser and precompute sample results for GitHub Pages."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from triage_agent.analysis import analyze_log


def build():
    logs = {
        "pytest": """tests/test_calc.py::test_add FAILED
>   assert add(2, 3) == 5

src/calc.py:5: in add
>   return a + b[0]
E   TypeError: 'int' object is not subscriptable

FAILED tests/test_calc.py::test_add - TypeError: 'int' object is not subscriptable
1 failed, 1 passed in 0.04s""",
        "Jest": """FAIL src/user.test.js
  ● renders the account
    TypeError: Cannot read properties of null (reading 'name')
      at render (src/user.js:18:4)
Tests: 1 failed, 3 passed""",
        "Go": """--- FAIL: TestLookup (0.00s)
panic: runtime error: index out of range [2] with length 2
    lookup_test.go:17
FAIL example.org/lookup""",
        "Rust": (ROOT / "examples/cargo_failure.log").read_text(encoding="utf-8").strip(),
    }
    sources = {name: (ROOT / "triage_agent" / (name + ".py")).read_text(encoding="utf-8")
               for name in ("parsers", "redaction", "analysis")}
    examples = {k: dict(log=v, report=analyze_log(v).to_dict()) for k, v in logs.items()}
    return json.dumps(dict(examples=examples, sources=sources), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    (ROOT / "docs/play/bundle.json").write_text(build(), encoding="utf-8")
