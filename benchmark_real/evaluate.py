#!/usr/bin/env python3
"""Evaluate the rule-based parser on benchmark_real/cases.json.

Conditions:
  rules       triage_agent.parsers.parse_failure_log (auto framework detect)
  rules+mock  triage_agent.providers.Provider("mock").analyze — a scripted
              deterministic stand-in, NOT a real LLM. Its numbers must never
              be reported as LLM performance.

Metrics: category accuracy (overall / per split / per language), per-category
precision/recall/F1 (precision's complement is the false-positive rate for
that category), confident-wrong rate (predicted a specific category, wrong —
the operational false alarm), unknown rate, framework-hint agreement,
failed-test extraction rate, latency mean/p50/p95.

Writes results.json, results.csv, RESULTS.md next to this script.
"""
from __future__ import annotations

import csv
import io
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from triage_agent.parsers import parse_failure_log  # noqa: E402
from triage_agent.providers import Provider  # noqa: E402

REPEATS = 5  # latency repeats per case; prediction from the first run


def run_case(case: dict, condition: str) -> dict:
    pred, times = None, []
    for _ in range(REPEATS):
        start = time.perf_counter_ns()
        if condition == "rules":
            r = parse_failure_log(case["log"])
            out = {"category": r["category"], "framework": r["framework"],
                   "failed_tests": r["failed_tests"], "file": r["file"],
                   "line": r["line"], "passed": r["passed"]}
        else:  # rules+mock
            res = Provider("mock").analyze(case["log"])
            out = ({"category": "passed", "framework": None, "failed_tests": [],
                    "file": None, "line": None, "passed": True} if res is None else
                   {"category": res.category, "framework": None,
                    "failed_tests": res.failed_tests, "file": res.file,
                    "line": res.line, "passed": False})
        times.append((time.perf_counter_ns() - start) / 1e6)
        pred = pred or out
    expected = case["expected"]["category"]
    return {
        "id": case["id"], "language": case["language"], "split": case["split"],
        "condition": condition, "expected_category": expected,
        "predicted_category": pred["category"],
        "correct": pred["category"] == expected,
        "confident_wrong": pred["category"] not in ("unknown", expected),
        "framework_hint": case["framework_hint"],
        "predicted_framework": pred["framework"],
        "framework_match": (None if pred["framework"] is None else
                            pred["framework"] == case["framework_hint"]),
        "failed_test_extracted": bool(pred["failed_tests"]),
        "predicted_passed": pred["passed"],
        "latency_ms_median": statistics.median(times),
        "source_url": case["source"]["url"],
    }


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    cats = sorted({r["expected_category"] for r in rows} |
                  {r["predicted_category"] for r in rows})
    per_cat = {}
    for cat in cats:
        tp = sum(r["expected_category"] == cat == r["predicted_category"] for r in rows)
        fp = sum(r["expected_category"] != cat == r["predicted_category"] for r in rows)
        fn = sum(r["expected_category"] == cat != r["predicted_category"] for r in rows)
        per_cat[cat] = {
            "support": tp + fn, "predicted": tp + fp, "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
        }
        p, rc = per_cat[cat]["precision"], per_cat[cat]["recall"]
        per_cat[cat]["f1"] = (2 * p * rc / (p + rc)) if p and rc else None
    lat = sorted(r["latency_ms_median"] for r in rows)
    fw = [r["framework_match"] for r in rows if r["framework_match"] is not None]
    return {
        "n": n,
        "category_accuracy": sum(r["correct"] for r in rows) / n if n else None,
        "confident_wrong_rate": sum(r["confident_wrong"] for r in rows) / n if n else None,
        "unknown_rate": sum(r["predicted_category"] == "unknown" for r in rows) / n if n else None,
        "framework_hint_agreement": sum(fw) / len(fw) if fw else None,
        "failed_test_extraction_rate":
            sum(r["failed_test_extracted"] for r in rows) / n if n else None,
        "predicted_passed_rate":
            sum(r["predicted_passed"] for r in rows) / n if n else None,
        "latency_ms": {"mean": statistics.mean(lat) if lat else None,
                       "p50": lat[len(lat) // 2] if lat else None,
                       "p95": lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None},
        "per_category": per_cat,
        "confusion": {f"{e} -> {p}": c for (e, p), c in sorted(Counter(
            (r["expected_category"], r["predicted_category"]) for r in rows).items())},
    }


def pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def main() -> int:
    cases = json.loads((HERE / "cases.json").read_text())
    # Cases whose log text was removed in the license audit (log: null, see
    # license_audit.json) keep their metadata/expected label but cannot be
    # evaluated; skip them and report the exclusion explicitly.
    evaluated = [c for c in cases if c.get("log")]
    skipped = [c["id"] for c in cases if not c.get("log")]
    report: dict = {"cases": len(cases),
                    "evaluated_cases": len(evaluated),
                    "skipped_log_excluded_cases": skipped,
                    "note": "rules = triage_agent.parsers; rules+mock = scripted "
                            "mock provider, NOT a real LLM",
                    "conditions": {}}
    all_rows = []
    for condition in ("rules", "rules+mock"):
        rows = [run_case(c, condition) for c in evaluated]
        all_rows += rows
        report["conditions"][condition] = {
            "overall": summarize(rows),
            "by_split": {s: summarize([r for r in rows if r["split"] == s])
                         for s in ("dev", "eval")},
            "by_language": {lang: summarize([r for r in rows if r["language"] == lang])
                            for lang in sorted({r["language"] for r in rows})},
        }
    report["rows"] = all_rows
    (HERE / "results.json").write_text(json.dumps(report, indent=1))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(all_rows[0]))
    w.writeheader()
    w.writerows(all_rows)
    (HERE / "results.csv").write_text(buf.getvalue())

    lines = ["# Real-log benchmark results", "",
             f"{len(evaluated)} of {len(cases)} real failure-log excerpts from "
             "public GitHub issues evaluated (see README.md for provenance and "
             f"limits). {len(skipped)} cases are skipped because their log text "
             "was removed in the 2026-12-28 license audit (metadata and labels "
             "retained in cases.json; manifest in license_audit.json): "
             + (", ".join(skipped) if skipped else "none") + ".", "",
             "**`rules+mock` is a scripted deterministic mock, not a real LLM.** "
             "No real LLM was run.", ""]
    for condition, data in report["conditions"].items():
        lines += [f"## {condition}", "",
                  "| Slice | N | Category acc | Confident-wrong (FP) | Unknown | "
                  "Framework agree | Test extracted | Mean ms | p95 ms |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        slices = [("overall", data["overall"])] + \
                 [(f"split:{k}", v) for k, v in data["by_split"].items()] + \
                 [(f"lang:{k}", v) for k, v in data["by_language"].items()]
        for name, s in slices:
            lines.append(
                f"| {name} | {s['n']} | {pct(s['category_accuracy'])} | "
                f"{pct(s['confident_wrong_rate'])} | {pct(s['unknown_rate'])} | "
                f"{pct(s['framework_hint_agreement'])} | "
                f"{pct(s['failed_test_extraction_rate'])} | "
                f"{s['latency_ms']['mean']:.3f} | {s['latency_ms']['p95']:.3f} |")
        lines += ["", "Per-category (overall):", "",
                  "| Category | Support | Predicted | Precision | Recall | F1 |",
                  "|---|---:|---:|---:|---:|---:|"]
        for cat, m in sorted(data["overall"]["per_category"].items()):
            lines.append(f"| {cat} | {m['support']} | {m['predicted']} | "
                         f"{pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} |")
        lines += ["", "Confusions (expected -> predicted, errors only):", ""]
        for k, c in data["overall"]["confusion"].items():
            e, p = k.split(" -> ")
            if e != p:
                lines.append(f"- {k}: {c}")
        lines.append("")
    lines += ["## Reading the scores", "",
              "- Category accuracy is exact match against the reviewed ground-truth "
              "category in cases.json (rationale per case).",
              "- Confident-wrong = predicted a specific category that is not the "
              "truth; this is the false-alarm rate. There are no passing-log "
              "negative cases, so false positives on passing logs are NOT measured.",
              "- Framework agreement compares parser auto-detection with the "
              "collector's framework hint, not an independent annotation.",
              "- Latency is the median of "
              f"{REPEATS} in-process runs per case on this machine; treat as "
              "order-of-magnitude only.",
              "- Reproduce: `python3 benchmark_real/evaluate.py` (offline). "
              "Re-collect: `python3 benchmark_real/collect.py candidates && "
              "python3 benchmark_real/collect.py build` (network, cached).", ""]
    (HERE / "RESULTS.md").write_text("\n".join(lines))
    print(f"evaluated {len(evaluated)}/{len(cases)} cases; "
          f"skipped {len(skipped)} log-excluded: {', '.join(skipped)}")
    for condition, data in report["conditions"].items():
        o = data["overall"]
        print(condition, "n=", o["n"], "acc=", pct(o["category_accuracy"]),
              "confident_wrong=", pct(o["confident_wrong_rate"]),
              "unknown=", pct(o["unknown_rate"]),
              "mean_ms=", round(o["latency_ms"]["mean"], 3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
