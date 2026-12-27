#!/usr/bin/env python3
"""Evaluate the CURRENT rule parser on holdout2/cases.json, once, untuned.

Reuses ../evaluate.py run_case/summarize so metrics match the original
benchmark exactly (rules condition only; no mock). Writes results.json
and README.md next to this script. Offline.
"""
from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("bench_evaluate", HERE.parent / "evaluate.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def pct(x) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def main() -> int:
    cases = json.loads((HERE / "cases.json").read_text())
    rows = [bench.run_case(c, "rules") for c in cases]
    report = {
        "cases": len(cases),
        "note": "holdout2: independent set (2019-2021 issues, no repo/URL "
                "overlap with ../cases.json, permissive licenses only); "
                "current rules evaluated once, no tuning on this set",
        "conditions": {"rules": {
            "overall": bench.summarize(rows),
            "by_language": {lang: bench.summarize(
                [r for r in rows if r["language"] == lang])
                for lang in sorted({r["language"] for r in rows})},
        }},
        "rows": rows,
    }
    (HERE / "results.json").write_text(json.dumps(report, indent=1))
    o = report["conditions"]["rules"]["overall"]
    lines = [
        "# Holdout2 — independent evaluation set", "",
        f"{len(cases)} real failure-log excerpts from public GitHub issues "
        "created 2019-01-30 … 2021-12-25, collected with `collect.py` in "
        "this directory (15 unauthenticated GitHub Search API queries; "
        "see `collection_log.json`).", "",
        "## Independence and provenance", "",
        "- **No overlap with the original 105**: queries were restricted to "
        "`created:2019-01-01..2021-12-31` (original used `created:>2022-01-01`), "
        "and any repo or issue URL in `../cases.json` was excluded outright "
        "(14 candidates rejected for overlap). Verified: 0 shared URLs, "
        "0 shared repos, 1 case per repo within holdout2.",
        "- **Licenses**: permissive only — "
        + ", ".join(f"{k} {v}" for k, v in sorted(
            Counter(c["source"]["license"] for c in cases).items()))
        + ". SPDX id scraped from the public repo page (`spdxId`), recorded "
        "per case in `source.license` / `source.license_source`; issue text "
        "itself is under GitHub's terms, excerpts are short factual log "
        "snippets kept with attribution (source URL).",
        "- **Labels**: proposed from the primary diagnostic's semantics by "
        "`../collect.py:propose_category` (independent of "
        "`triage_agent.parsers`), then every selected case was manually "
        "reviewed. `labels.json` records 5 category overrides (all "
        "generic-FAIL/unknown proposals whose excerpt plainly showed an "
        "expected/actual assertion mismatch, plus 1 unknown kept with a "
        "reviewed rationale) and 3 exclusions (multi-error excerpts with "
        "no single primary category). Each case stores `expected.rationale`.",
        "- **Redaction**: same masking as the original benchmark (emails, "
        "home/Windows user paths, URL credentials, token prefixes, "
        "bearer/basic auth, secret assignments), applied to the log and to "
        "title/primary_error/rationale metadata; residual scan clean on "
        f"all {len(cases)} full records "
        f"({sum(bool(c['redaction']['applied']) for c in cases)} cases had "
        "redactions applied).",
        "- **No tuning**: parser rules were not changed using this set; "
        "`evaluate.py` here was run once after selection was frozen.", "",
        "## Coverage", "",
        "| Language | Cases |", "|---|---:|",
    ]
    for lang, n in sorted(Counter(c["language"] for c in cases).items()):
        lines.append(f"| {lang} | {n} |")
    lines += ["", "Categories: " + ", ".join(
        f"{k} {v}" for k, v in sorted(
            Counter(c["expected"]["category"] for c in cases).items(),
            key=lambda kv: -kv[1])) + ". No resource_exhaustion, "
        "configuration_error or environment_mismatch cases were selected; "
        "category counts are round-robin balanced, not natural prevalence.", "",
        "## Results (rules, current parser, untuned)", "",
        "| Slice | N | Category acc | Confident-wrong | Unknown | "
        "Framework agree | Test extracted | Mean ms | p95 ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    slices = [("overall", o)] + [
        (f"lang:{k}", v) for k, v in
        report["conditions"]["rules"]["by_language"].items()]
    for name, s in slices:
        lines.append(
            f"| {name} | {s['n']} | {pct(s['category_accuracy'])} | "
            f"{pct(s['confident_wrong_rate'])} | {pct(s['unknown_rate'])} | "
            f"{pct(s['framework_hint_agreement'])} | "
            f"{pct(s['failed_test_extraction_rate'])} | "
            f"{s['latency_ms']['mean']:.3f} | {s['latency_ms']['p95']:.3f} |")
    lines += ["", "Errors (expected -> predicted):", ""]
    errors = [r for r in rows if not r["correct"]]
    if errors:
        for r in errors:
            lines.append(f"- `{r['id']}` {r['expected_category']} -> "
                         f"{r['predicted_category']} ({r['source_url']})")
    else:
        lines.append("- none")
    lines += ["", "## Limits", "",
              "- Older issues (2019–2021) than the original set, so framework "
              "output formats skew older (e.g. pre-1.65 Rust panic format, "
              "Jest 26/27). That is the price of a disjoint time window.",
              "- Single-reviewer labels; boundary calls (TS2307 dependency "
              "vs compilation, SyntaxError compilation vs configuration, "
              "NoneType TypeError type_mismatch vs null_reference, flaky "
              "vs timeout) follow the per-case rationale.",
              "- Issue-pasted logs only (unauthenticated CI log download is "
              "not available), same bias as the original benchmark.",
              "- Reproduce: `python3 benchmark_real/holdout2/collect.py "
              "candidates && python3 benchmark_real/holdout2/collect.py "
              "build && python3 benchmark_real/holdout2/evaluate.py` "
              "(collection needs network; evaluation is offline).", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    print("rules n=", o["n"], "acc=", pct(o["category_accuracy"]),
          "confident_wrong=", pct(o["confident_wrong_rate"]),
          "unknown=", pct(o["unknown_rate"]),
          "errors=", len(errors))
    for r in errors:
        print(" ", r["id"], r["expected_category"], "->", r["predicted_category"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
