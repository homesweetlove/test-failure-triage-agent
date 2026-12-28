import csv
import json
from collections import Counter

from scripts.run_benchmark import DIRECTORY, run


def test_corpus():
    cases = json.loads((DIRECTORY / "cases.json").read_text(encoding="utf-8"))
    assert len(cases) >= 54
    assert len({c["id"] for c in cases}) == len(cases)
    splits = {}
    for split in ("dev", "eval"):
        subset = [c for c in cases if c["split"] == split]
        splits[split] = {c["log"] for c in subset}
        assert len(splits[split]) == len(subset)
        assert any(c["expected"]["category"] == "passed" for c in subset)
        assert any(c.get("insufficient_info") for c in subset)
        assert {c["framework"] for c in subset} == {"pytest", "unittest", "jest", "vitest", "cargo", "go"}
    assert not splits["dev"] & splits["eval"]
    assert len(splits["eval"] | splits["dev"]) == len(cases)
    assert abs(len(splits["eval"]) - len(splits["dev"])) <= 2
    for case in cases:
        assert {"file", "line", "category", "failed_test"} <= case["expected"].keys()
    counts = Counter(c["language"] for c in cases
                     if c["expected"]["category"] != "passed" and not c.get("insufficient_info"))
    assert counts["python"] >= 20 and counts["rust"] >= 10 and counts["go"] >= 5
    assert counts["javascript"] + counts["typescript"] >= 15


def test_offline_benchmark(tmp_path):
    report = run(tmp_path)
    assert json.loads((tmp_path / "results.json").read_text()) == report
    assert "parsers disabled" in (tmp_path / "RESULTS.md").read_text(encoding="utf-8")
    with (tmp_path / "results.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 5 * sum(report[s]["B"]["cases"] for s in ("dev", "eval"))
    for split in ("dev", "eval"):
        data = report[split]
        for code in "DE":
            assert data[code]["status"] == "not_run" and data[code]["reason"]
        for code in "BC":
            metrics = data[code]
            assert metrics["false_positive_rate"] == 0
            assert metrics["patch_success"] is None
            assert metrics["mean_latency_ms"] >= 0 and metrics["p95_latency_ms"] >= 0
            assert metrics["category_accuracy"] > data["A"]["category_accuracy"]
            assert 0 < metrics["root_cause_keyword_accuracy"] <= 1
            assert metrics["denominators"]["file_accuracy"] < metrics["cases"]
        assert data["C"]["mean_tokens"] > 0
    assert report["eval"]["C"]["tool_calls"] > 0


def test_bundled_mock_patch():
    from scripts.run_benchmark import measure

    cases = json.loads((DIRECTORY / "cases.json").read_text(encoding="utf-8"))
    sample = next(case for case in cases if case.get("fixture") == "sample_repo")
    row = measure(sample, "C", trusted=True)
    assert row["patch_proposed"] and row["patch_success"] and row["regression_pass"]
    assert row["false_success_rate"] is False
