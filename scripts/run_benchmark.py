"""Offline synthetic benchmark. Use --trusted-local to verify the bundled pytest fixture."""
import argparse
import csv
import json
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from triage_agent.analysis import analyze_log
from triage_agent.llm import MockLLM, parse_action
from triage_agent.providers import Provider
from triage_agent.tools import Toolbox
from triage_agent.verification import VerificationPolicy

DIRECTORY = ROOT / "benchmark"
CONDITIONS = {
    "A": "Existing baseline approximation (parsers disabled)",
    "B": "Rules",
    "C": "Rules + mock provider / MockLLM fixture",
    "D": "Real LLM",
    "E": "Real LLM + verification",
}
SKIP = "No API key supplied. Offline benchmark."
RATES = ("category_accuracy", "file_accuracy", "line_accuracy", "failed_test_accuracy",
         "root_cause_keyword_accuracy", "patch_success", "regression_pass",
         "false_success_rate", "false_positive_rate")


def mock_fixture(log, trusted):
    """Only the bundled sample has source and tests. Never select a repo from log text."""
    model = MockLLM()
    messages = [dict(role="user", content="Diagnose failure.log and verify a minimal fix.")]
    tokens = calls = 0
    verification = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "failure.log"
        path.write_text(log, encoding="utf-8")
        box = Toolbox(ROOT / "examples/sample_repo", path,
                      policy=VerificationPolicy(trusted_local=trusted))
        for _ in range(10):
            reply = model.complete(messages)
            tokens += reply.input_tokens + reply.output_tokens
            action = parse_action(reply.text)
            if "final" in action:
                return action["final"], verification, tokens, calls
            name = action["tool"]
            result = box.call(name, action["arguments"])
            calls += 1
            if name == "run_tests":
                verification = result
                # Keep variable pytest timings out of the model context.
                result = {"passed": result["passed"]}
            messages.append(dict(role="assistant", content=reply.text))
            messages.append(dict(role="tool", content=json.dumps(dict(tool=name, ok=True, result=result))))
    raise RuntimeError("Mock tool budget exhausted")


def measure(case, condition, trusted):
    row = {k: case[k] for k in ("id", "split", "language", "framework")}
    row.update(condition=condition, status="completed", reason="")
    if condition in ("D", "E"):
        return dict(row, status="not_run", reason=SKIP)

    log = case["log"]
    tokens = calls = 0
    final, verification = {}, {}
    start = time.perf_counter_ns()
    if condition == "A":
        result = None
    elif condition == "B":
        result = analyze_log(log)
    else:
        provider = Provider("mock")
        result = provider.analyze(log)
        tokens = sum(provider.usage or ())
        if case.get("fixture") == "sample_repo" and case["framework"] == "pytest":
            final, verification, extra, calls = mock_fixture(log, trusted)
            tokens += extra
    elapsed = (time.perf_counter_ns() - start) / 1e6
    expected = case["expected"]
    passing = expected["category"] == "passed"
    category = result.category if result else ("unknown" if condition == "A" else "passed")
    file = result.file if result else None
    line = result.line if result else None
    test = result.failed_tests[0] if result and result.failed_tests else None
    cause = " ".join(result.root_cause_candidates) if result else ""
    key = expected.get("keyword")
    checked = verification.get("applied") and verification.get("focused")
    claimed = bool(final.get("verified") or (result and result.verified))
    verified = bool(checked and verification["verified"])
    return dict(row, category=category, file=file, line=line, failed_test=test, root_cause=cause,
                category_accuracy=None if passing else category == expected["category"],
                file_accuracy=file == expected["file"] if expected["file"] else None,
                line_accuracy=line == expected["line"] if expected["line"] else None,
                failed_test_accuracy=test == expected["failed_test"] if expected["failed_test"] else None,
                root_cause_keyword_accuracy=key.casefold() in cause.casefold() if key else None,
                patch_proposed=bool(final.get("patch")), claimed_success=claimed,
                patch_success=verification["focused"]["passed"] if checked else None,
                regression_pass=verified if checked and "exit_code" in verification else None,
                false_success_rate=not verified if claimed else None,
                false_positive_rate=result is not None if passing else None,
                latency_ms=elapsed, tokens=tokens, token_source=MockLLM.token_source if condition == "C" else "none",
                tool_calls=calls)


def summarize(rows):
    if rows[0]["status"] == "not_run":
        return dict(status="not_run", reason=SKIP)
    summary = dict(status="completed", cases=len(rows), denominators={})
    for field in RATES:
        values = [r[field] for r in rows if r[field] is not None]
        summary["denominators"][field] = len(values)
        summary[field] = statistics.mean(values) if values else None
    times = sorted(r["latency_ms"] for r in rows)
    summary.update(mean_latency_ms=statistics.mean(times),
                   p95_latency_ms=times[math.ceil(.95 * len(times)) - 1],
                   mean_tokens=statistics.mean(r["tokens"] for r in rows),
                   tool_calls=sum(r["tool_calls"] for r in rows))
    return summary


def markdown(report):
    lines = ["# Synthetic log benchmark", "",
             "Reproduce with `.venv/bin/python scripts/run_benchmark.py --trusted-local`. "
             "This opts into pytest on the bundled Python sample in temporary copies. "
             "Omit the flag for analysis only. This synthetic benchmark uses saved Rust and Go logs. Separate CI tests generate real failures.",
             "", f"Trusted local execution enabled: {report['trusted_local']}.", ""]
    for split in ("eval", "dev"):
        lines.extend([f"## {split.title()}", "",
                      "| Condition | N | Category | File | Line | Test | Keyword | Patch | Regression | False success | Passing FP | Mean ms | p95 ms | Mean tokens | Tools |",
                      "|---|" + "---:|" * 14])
        for code, label in CONDITIONS.items():
            s = report[split][code]
            cells = [f"{code} · {label}"]
            if s["status"] == "not_run":
                cells.append("not_run")
            else:
                cells.append(str(s["cases"]))
                for field in RATES:
                    n = s["denominators"][field]
                    cells.append(f"{s[field]:.1%} ({n})" if n else "n/a")
                cells.extend(f"{s[k]:.5f}" for k in ("mean_latency_ms", "p95_latency_ms"))
                cells.extend([f"{s['mean_tokens']:.1f}", str(s["tool_calls"])])
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    lines.extend([
        "## Reading the scores", "",
        "- A approximates pre-existing capability by returning unknown with no parse or failure alert. "
        "B uses automatic framework detection. C scores the same analysis via the mock provider, "
        "adding the scripted MockLLM tool loop only where bundled source exists. "
        "D and E were not run. " + SKIP,
        "- Parentheses show denominators. Category uses failures including unknown. File, line and first test "
        "score exact matches separately where annotated. Keyword checks a manually selected case-insensitive "
        "substring in root cause candidates. This measures diagnostic overlap, not causal understanding.",
        "- Patch measures focused pytest passes for applied proposals. Regression requires a full suite pass "
        "with all original tests accounted for. False success counts unsupported verification claims among "
        "success claims. Passing FP counts failure reports among passing logs. Empty denominators yield n/a.",
        "- Latency measures wall time per case including any verification, with nearest-rank p95. "
        "Timings vary across runs. Case order and predictions are deterministic. Tokens are mock estimates "
        "(characters / 4) averaged over all cases. Tools count total model-requested calls.", ""])
    return "\n".join(lines)


def run(output=DIRECTORY, trusted=False):
    cases = json.loads((DIRECTORY / "cases.json").read_text(encoding="utf-8"))
    rows = [measure(case, code, trusted) for code in CONDITIONS for case in cases]
    report = dict(conditions=CONDITIONS, trusted_local=trusted, token_source=MockLLM.token_source)
    for split in ("eval", "dev"):
        report[split] = {code: summarize([r for r in rows if r["split"] == split and r["condition"] == code])
                         for code in CONDITIONS}
    output.mkdir(exist_ok=True, parents=True)
    with (output / "results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (output / "RESULTS.md").write_text(markdown(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trusted-local", action="store_true", help="Run pytest on the bundled example")
    parser.add_argument("--out", type=Path, default=DIRECTORY)
    options = parser.parse_args()
    run(options.out, options.trusted_local)
