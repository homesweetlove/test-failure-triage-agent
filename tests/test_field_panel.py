import csv
import json
import re
from collections import Counter

from benchmark_real.field.panel import HERE, digest, extract, previous
from triage_agent.parsers import CATEGORIES


def test_field_ledger():
    with (HERE / "cases.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    queries = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))
    repos = previous()
    assert Counter(r["source"] for r in rows) == dict.fromkeys(("py", "go", "rs", "js", "ts"), 40)
    assert len({r["sha256"] for r in rows}) == 200
    for row in rows:
        match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/issues/\d+", row["url"])
        assert match and match[1].lower() not in repos
        repos.add(match[1].lower())
        assert row["query"] in queries and row["query"].endswith("-" + row["source"])
        assert re.fullmatch("[0-9a-f]{64}", row["sha256"])
        assert all(row[key] in CATEGORIES for key in ("reference", "baseline", "candidate"))
    for key in ("baseline", "candidate"):
        assert sum(r[key] == r["reference"] for r in rows) == 171


def test_field_extract_requires_local_diagnostic():
    marker = "--- FAIL: TestBounds"
    error = "panic: runtime error: index out of range"
    body = f"{marker}\n{error}\nFAIL example"
    assert extract(marker, "go") is None
    assert extract(marker + "\ncontext\n" * 60 + error, "go") is None
    assert digest(extract(body, "go")) == digest(body)


def test_replay_excludes_missing_and_edited_issues(tmp_path, capsys):
    from benchmark_real.field.replay import replay

    body = "--- FAIL: TestBounds\npanic: runtime error: index out of range\nFAIL example"
    row = dict(query="00-go", source="go", sha256=digest(body), reference="index_error",
               candidate="index_error")
    batch = {"items": [{"url": "a", "body": body}, {"url": "b", "body": body + " edited"}]}
    (tmp_path / "00-go.json").write_text(json.dumps(batch), encoding="utf-8")
    rows = [dict(row, url=url) for url in "abc"]
    assert replay(rows, {"00-go": "unused"}, tmp_path) == 1
    assert "matched=1/3 missing=1 drift=1 agreement=1/1" in capsys.readouterr().out


def test_followup_panels():
    def read(name):
        with (HERE / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    original = {r["url"]: r for r in read("cases.csv")}
    seen = previous() | {"/".join(url.split("/")[3:5]).lower() for url in original}
    for name, size, expected in (("reuse.csv", 199, [170, 178]), ("fresh.csv", 50, [42, 43])):
        rows = read(name)
        assert len(rows) == len({r["sha256"] for r in rows}) == size
        for r in rows:
            if name == "reuse.csv":
                old = original[r["url"]]
                assert all(r[k] == old[k] for k in ("reference", "sha256", "query", "source"))
                assert r["baseline"] == old["candidate"]
            else:
                repo = "/".join(r["url"].split("/")[3:5]).lower()
                assert repo not in seen
                seen.add(repo)
            assert all(r[k] in CATEGORIES for k in ("baseline", "candidate", "reference"))
        assert [sum(r[k] == r["reference"] for r in rows) for k in ("baseline", "candidate")] == expected


def test_short_cpu_panel():
    from experiments.cpu_advice.field_report import HERE as cpu_dir, summarize

    with (HERE / "cases.csv").open(encoding="utf-8", newline="") as f:
        refs = {r["source"] + r["rank"]: r for r in csv.DictReader(f)}
    with (cpu_dir / "field_scores.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        ref = refs[row["id"]]
        assert ref["reference"] == row["target"]
        assert int(ref["query"][:2]) < 5
        assert re.fullmatch("[0-9a-f]{64}", row["sha256"])
        assert row["prediction"] in (*CATEGORIES, "invalid")
    stats = summarize(rows)
    assert (stats["rules"], stats["model"], stats["invalid"]) == (19, 0, 2)
    assert (stats["available"], stats["selective"]) == (19, 4)
