"""Validate the offline experiment ledger without loading GGUF files."""
import csv
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parents[1] / "experiments" / "cpu_advice"


def test_paired_ledger(capsys):
    report = runpy.run_path(str(HERE / "review.py"))["report"]
    report(HERE / "scores.csv")
    with (HERE / "scores.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 60
    assert {int(r["number"]) for r in rows} == set(range(1, 61))
    assert all(r["cause"] in ("0", "1") and r["check"] in ("0", "1") for r in rows)
    assert all(r["cause"] == r["check"] == "0" for r in rows if r["status"] == "fallback")
    assert "all rules 15" in capsys.readouterr().out


def test_comparison_excludes_targets_and_preserves_fallback(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HERE))
    run = runpy.run_path(str(HERE / "compare.py"))["run"]

    class Model:
        calls = 0

        def create_chat_completion(self, messages, **kwargs):
            self.calls += 1
            assert "secret-reference" not in json.dumps(messages)
            assert kwargs["temperature"] == 0
            return {"choices": [{"message": {"content": "invalid-json"}}],
                    "usage": {"prompt_tokens": 99, "completion_tokens": 5}}

    model = Model()
    sample = dict(id="sample", log="FAILED test.py::test_x - IndexError: bad",
                  target="secret-reference", rubric="secret-reference")
    path = tmp_path / "rows"
    with path.open("w") as f:
        run(model, [sample], f)
    row = json.loads(path.read_text())
    assert model.calls == 2 and row["prediction"] == "invalid"
    assert row["status"] == "fallback" and row["rules"] == "index_error"
    assert row["next_step"] is None and row["explanation"] is None
