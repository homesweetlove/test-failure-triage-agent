"""Repeat the buggy/fixed demo N times and report medians of REAL local measurements.

Usage: python scripts/benchmark.py --trusted-local [--runs 7] [--llm mock|openai]
Each run happens in a fresh subprocess so SDK state never leaks between runs.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def one_run(scenario: str, llm: str, trusted_local: bool = False) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [sys.executable, "-m", "triage_agent", "--scenario", scenario, "--llm", llm, "--out", tmp]
        if trusted_local:
            cmd.append("--trusted-local")
        env = dict(os.environ, SENTRY_AGENT_HINTS="0")
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env)
        if proc.returncode not in (0, 1):
            proc.check_returncode()
        if proc.returncode == 1 and not list(Path(tmp).glob("result_*.json")):
            proc.check_returncode()
        label = scenario if llm == "mock" else f"{scenario}_{llm}"
        res = json.loads((Path(tmp) / f"result_{label}.json").read_text())
        spans = [json.loads(l) for l in (Path(tmp) / f"spans_{label}.jsonl").read_text().splitlines()]
    spans = [s for s in spans if s["trace_id"] == res["trace_id"]]
    gen_ai = [s for s in spans if (s["op"] or "").startswith("gen_ai.")]
    agent = next(s for s in spans if s["op"] == "gen_ai.invoke_agent")
    verify = next(s for s in spans if s["op"] == "triage.verify")
    return {
        "wall_ms": res["wall_ms"],
        "agent_span_ms": agent["duration_ms"],
        "agent_excluding_verify_ms": round(agent["duration_ms"] - verify["duration_ms"], 3),
        "verify_ms": verify["duration_ms"],
        "spans_total": len(spans),
        "gen_ai_spans": len(gen_ai),
        "chat_spans": sum(1 for s in spans if s["op"] == "gen_ai.chat"),
        "tool_spans": sum(1 for s in spans if s["op"] == "gen_ai.execute_tool"),
        "tool_error_spans": sum(1 for s in spans if s["op"] == "gen_ai.execute_tool" and s["status"] != "ok"),
        "retries": res["stats"]["retries"],
        "input_tokens": res["stats"]["input_tokens"],
        "output_tokens": res["stats"]["output_tokens"],
        "token_source": res["stats"]["token_source"],
        "verified": res["verification"]["passed"],
        "destination": res["sentry_destination"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=7)
    ap.add_argument("--llm", choices=["mock", "openai"], default="mock")
    ap.add_argument("--trusted-local", action="store_true", help="Run pytest on the bundled example")
    a = ap.parse_args()
    out = {"runs_per_scenario": a.runs, "llm_backend": a.llm, "scenarios": {}}
    for sc in ("buggy", "fixed"):
        runs = [one_run(sc, a.llm, a.trusted_local) for _ in range(a.runs)]
        med = {}
        for k in runs[0]:
            vals = [r[k] for r in runs]
            med[k] = statistics.median(vals) if isinstance(vals[0], (int, float)) and not isinstance(vals[0], bool) else vals[0]
        out["scenarios"][sc] = {"median": med, "runs": runs}
    suffix = "" if a.llm == "mock" else f"_{a.llm}"
    dest = ROOT / "artifacts" / f"benchmark{suffix}.json"
    dest.write_text(json.dumps(out, indent=2))
    keys = ["wall_ms", "agent_excluding_verify_ms", "verify_ms", "spans_total", "gen_ai_spans", "chat_spans", "tool_spans", "tool_error_spans", "retries", "input_tokens", "output_tokens", "verified"]
    print(f"median over {a.runs} runs, llm={a.llm}")
    print(f"{'metric':28s} {'buggy':>12s} {'fixed':>12s}")
    for k in keys:
        print(f"{k:28s} {str(out['scenarios']['buggy']['median'][k]):>12s} {str(out['scenarios']['fixed']['median'][k]):>12s}")
    print("token_source:", out["scenarios"]["fixed"]["median"]["token_source"])
    print("destination:", out["scenarios"]["fixed"]["median"]["destination"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
