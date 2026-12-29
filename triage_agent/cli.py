"""Command-line interface.

Examples:
    python -m triage_agent --demo                      # both scenarios, mock model, local spans
    python -m triage_agent --scenario buggy --mock-llm
    python -m triage_agent --scenario fixed --llm openai   # external use requires TRIAGE_ALLOW_EXTERNAL=1
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .advice import MODES, diagnose
from .providers import DEFAULTS, Provider, ProviderError
from .redaction import redact, mask_secrets
from .html_report import render_html
from .report import render_json, render_markdown
from .llm import MockLLM, OpenAICompatLLM
from .tools import Toolbox, ToolError, _read_file
from .verification import VerificationPolicy

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = ROOT / "examples" / "sample_repo"
DEFAULT_LOG = ROOT / "examples" / "pytest_failure.log"
TASK = "Triage the failing test run in the log at {log}. Find the root cause, propose a minimal fix, and verify it."


def summarize_spans(spans: list[dict], trace_id: str | None) -> dict:
    mine = [s for s in spans if trace_id is None or s.get("trace_id") == trace_id]
    ops = Counter(s.get("op") or "(none)" for s in mine)
    tool_spans = [s for s in mine if s.get("op") == "gen_ai.execute_tool"]
    return {
        "spans_total": len(mine),
        "spans_by_op": dict(sorted(ops.items())),
        "tool_spans": len(tool_spans),
        "tool_error_spans": sum(1 for s in tool_spans if s.get("status") != "ok"),
        "retry_tool_spans": sum(1 for s in tool_spans if s.get("attributes", {}).get("triage.retry_of_failed_call")),
        "chat_spans": ops.get("gen_ai.chat", 0),
    }


def run_one(scenario: str, llm, repo: Path, log: Path, out_dir: Path, label: str, policy=None) -> dict:
    from . import tracing
    from .agent import TriageAgent

    jsonl = out_dir / f"spans_{label}.jsonl"
    cap = tracing.init_tracing(jsonl)
    agent = TriageAgent(llm, Toolbox(repo, log, scenario, policy=policy), conversation_id=f"triage-{label}")
    result = agent.run(TASK.format(log=log.name))
    tracing.flush()
    result["span_summary"] = summarize_spans(cap.spans, result["trace_id"])
    result["spans_file"] = str(jsonl.relative_to(ROOT)) if jsonl.is_relative_to(ROOT) else str(jsonl)
    result["sentry_destination"] = "sentry_cloud (SENTRY_DSN set)" if tracing.sentry_cloud_enabled() else "local_capture_only (SENTRY_DSN unset; nothing sent to Sentry)"
    result = redact(result)
    (out_dir / f"result_{label}.json").write_text(json.dumps(result, indent=2, default=str))
    return result


def make_llm(kind: str):
    if kind == "mock":
        return MockLLM()
    return OpenAICompatLLM()


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error(mask_secrets(message))


def analyze_cli(argv):
    parser = _Parser(prog="triage_agent analyze", description="Analyze a log without running code.")
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--provider", choices=DEFAULTS, default="mock")
    parser.add_argument("--mode", choices=MODES, default="direct",
                        help="direct (legacy), hybrid (rules + advice), selective (advice for uncertain cases)")
    parser.add_argument("--model")
    parser.add_argument("--format", choices=("markdown", "json", "html"), default="markdown")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        log = _read_file(args.log, log=True)
        provider = Provider(args.provider, model=args.model, max_retries=2 if args.mode == "direct" else 0)
        result, advice = diagnose(log, provider, args.mode)
        if args.format == "html":
            stats = {}
            if provider.usage:
                stats = dict(input_tokens=provider.usage[0], output_tokens=provider.usage[1],
                             token_source=provider.token_source)
            report = render_html(result, stats=stats, log=log, advice=advice)
        else:
            report = (render_json(result, advice=advice) if args.format == "json"
                      else render_markdown(result, advice=advice))
        if args.out:
            args.out.write_text(report, encoding="utf-8")
        else:
            print(report)
    except (ProviderError, ToolError, ValueError, OSError) as exc:
        print(mask_secrets(str(exc)), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["analyze"]:
        return analyze_cli(argv[1:])
    ap = _Parser(epilog="Use triage_agent analyze --help for read-only log analysis.", prog="triage_agent", description="Trace test-failure triage with Sentry AI Agent Tracing.")
    ap.add_argument("--scenario", choices=["buggy", "fixed"], default="fixed")
    ap.add_argument("--demo", action="store_true", help="run both bundled scenarios (unsandboxed unless --bwrap)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--mock-llm", dest="llm", action="store_const", const="mock", help="deterministic offline model stand-in (default)")
    g.add_argument("--llm", dest="llm", choices=["mock", "openai"], help="'openai' = any OpenAI-compatible endpoint")
    ap.set_defaults(llm="mock")
    ap.add_argument("--repo", type=Path, default=DEFAULT_REPO)
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts")
    execution = ap.add_mutually_exclusive_group()
    execution.add_argument("--bwrap", action="store_true", help="Require Linux bubblewrap for pytest")
    execution.add_argument("--trusted-local", action="store_true", help="Allow unsandboxed pytest and proposed code")
    ap.add_argument("--max-fix-attempts", type=int, default=3)
    a = ap.parse_args(argv)
    if a.max_fix_attempts < 0:
        ap.error("expected nonnegative attempt limit")
    policy = VerificationPolicy(trusted_local=a.trusted_local or (a.demo and not a.bwrap), bwrap=a.bwrap, max_attempts=a.max_fix_attempts)
    if not a.repo.is_dir() or not a.log.is_file():
        ap.error("provide an existing --repo directory and --log file")
    if a.demo and (a.repo.resolve() != DEFAULT_REPO.resolve() or a.log.resolve() != DEFAULT_LOG.resolve()):
        ap.error("--demo is reserved for the bundled example")
    try:
        return _run(a, policy)
    except (OSError, ValueError, ToolError) as exc:
        print(mask_secrets(str(exc)), file=sys.stderr)
        return 1


def _run(a, policy):
    a.out.mkdir(parents=True, exist_ok=True)

    scenarios = ["buggy", "fixed"] if a.demo else [a.scenario]
    results = {}
    for sc in scenarios:
        label = sc if a.llm == "mock" else f"{sc}_{a.llm}"
        results[sc] = run_one(sc, make_llm(a.llm), a.repo, a.log, a.out, label, policy)
        r = results[sc]
        print(f"[{label}] verified={r['verification']['passed']} llm_calls={r['stats']['llm_calls']} "
              f"tool_calls={r['stats']['tool_calls']} tool_errors={r['stats']['tool_errors']} retries={r['stats']['retries']} "
              f"tokens_in={r['stats']['input_tokens']} tokens_out={r['stats']['output_tokens']} ({r['stats']['token_source']}) "
              f"wall_ms={r['wall_ms']} spans={r['span_summary']['spans_total']}")
        if r["verification"]["analysis_only"]:
            print("    analysis only (no enforced sandbox, --bwrap or --trusted-local required for pytest)")
        print(f"    destination: {r['sentry_destination']}")
    if a.demo:
        comp = {"llm_backend": a.llm, "scenarios": results}
        (a.out / f"comparison{'' if a.llm == 'mock' else '_' + a.llm}.json").write_text(json.dumps(comp, indent=2, default=str))
        return int(results["buggy"]["verification"]["passed"] or not results["fixed"]["verification"]["passed"])
    return 0 if r["verification"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
