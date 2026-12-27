"""Replay the public holdout with a loopback server. No model call without --yes."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from triage_agent.advice import diagnose
from triage_agent.analysis import analyze_log
from triage_agent.providers import Provider


def replay(cases, provider, mode):
    rows = []
    for case in cases:
        base = analyze_log(case["log"])
        start = time.perf_counter()
        result, advice = diagnose(case["log"], provider, mode)
        elapsed = time.perf_counter() - start
        if result != base:
            raise RuntimeError("Parser result changed")
        rows.append(dict(case_id=case["id"], status=(advice or {}).get("status", "none"),
                         reason=(advice or {}).get("reason"), seconds=round(elapsed, 4),
                         tokens=provider.usage, token_source=provider.token_source if provider.usage else None))
    attempted = [r for r in rows if r["status"] in ("available", "fallback")]
    return dict(mode=mode, cases=len(rows), attempts=len(attempted),
                status_counts=dict(Counter(r["status"] for r in rows)),
                median_attempt_seconds=statistics.median(r["seconds"] for r in attempted) if attempted else None,
                parser_changes=0, rows=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("openai-compatible", "ollama"), default="openai-compatible")
    parser.add_argument("--model", required=True)
    parser.add_argument("--mode", choices=("selective", "hybrid"), default="selective")
    parser.add_argument("--yes", action="store_true", help="send selected excerpts to a local server")
    args = parser.parse_args(argv)
    cases = json.loads((ROOT / "benchmark_real/holdout2/cases.json").read_text(encoding="utf-8"))
    provider = Provider(args.provider, model=args.model, allow_external=False,
                        api_key="", timeout=60, max_retries=0)
    if provider.external:
        parser.error("Only loopback endpoints are allowed")
    if not args.yes:
        # The dry run also checks parser stability without opening a socket.
        plan = replay(cases, Provider("mock"), args.mode)
        print(json.dumps(dict(dry_run=True, cases=plan["cases"], requests_sent=0,
                              planned=plan["status_counts"].get("disabled", 0))))
        return
    print(json.dumps(replay(cases, provider, args.mode), indent=2))


if __name__ == "__main__":
    main()
