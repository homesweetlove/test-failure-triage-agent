"""One-command local real-LLM benchmark over ``benchmark_real/cases.json``.

Examples (dry run first; nothing is sent without ``--yes``)::

    python -m triage_agent.benchmark_llm --provider gemini
    TRIAGE_ALLOW_EXTERNAL=1 GEMINI_API_KEY=... \
        python -m triage_agent.benchmark_llm --provider gemini --yes
    python -m triage_agent.benchmark_llm --provider ollama --yes

Cost safeguards, by design:

* Only ``gemini`` (free-tier model allowlist), ``ollama`` (loopback by
  default) and ``mock`` are offered. Paid providers are not options here.
* Default is a dry run that prints an estimate and sends nothing.
  Execution requires explicit ``--yes``; external requests additionally
  require ``TRIAGE_ALLOW_EXTERNAL=1`` (same opt-in as the providers).
* Hard caps on cases, per-case tokens and total tokens; a rate-limit
  delay between cases; retries disabled so HTTP 429 / quota errors abort
  the run immediately instead of being retried.
* API keys come from the environment only (no CLI flag) and logs are
  masked with :func:`triage_agent.redaction.mask_secrets` before sending
  (the provider masks again).

A Gemini API key from a project with billing enabled can still be charged
once free quota is exhausted; the allowlist and caps reduce, but cannot
eliminate, that risk. Use a free-tier (no billing) key and check the
dry-run estimate. Ollama on loopback and the mock never leave the host.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .llm import estimate_tokens
from .providers import DEFAULTS, Provider, ProviderError, _PROMPT
from .redaction import mask_secrets

# Models with a Gemini API free tier. Anything else (e.g. *-pro) is refused
# so a typo cannot silently select a paid-only model.
FREE_GEMINI_MODELS = frozenset({
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
    "gemini-1.5-flash-8b",
})
GEMINI_BASE_URL = DEFAULTS["gemini"][0]
OLLAMA_BASE_URL = DEFAULTS["ollama"][0]
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

DEFAULT_MAX_CASES = 20
HARD_MAX_CASES = 105
DEFAULT_MAX_TOKENS_PER_CASE = 2048
HARD_MAX_TOKENS_PER_CASE = 4096
DEFAULT_MAX_TOTAL_TOKENS = 40_960
HARD_MAX_TOTAL_TOKENS = 200_000
HARD_MAX_TIMEOUT = 120.0
# Free-tier Gemini request-per-minute limits are low; space requests out.
DEFAULT_GEMINI_DELAY = 6.0
MIN_GEMINI_DELAY = 1.0
HARD_MAX_DELAY = 60.0

ROOT = Path(__file__).resolve().parent.parent
ABORT_KINDS = frozenset({"rate_limit", "auth"})


class BenchmarkError(ValueError):
    """Invalid or unsafe benchmark configuration; nothing was sent."""


def default_cases_path() -> Path:
    for candidate in (Path.cwd() / "benchmark_real" / "cases.json",
                      ROOT / "benchmark_real" / "cases.json"):
        if candidate.is_file():
            return candidate
    return ROOT / "benchmark_real" / "cases.json"


def load_cases(path: Path) -> list[dict]:
    try:
        cases = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BenchmarkError(f"cannot read cases file: {mask_secrets(str(exc))}") from None
    if not isinstance(cases, list) or not cases:
        raise BenchmarkError("cases file must contain a non-empty JSON list")
    runnable = []
    for case in cases:
        if not isinstance(case, dict):
            raise BenchmarkError("each case must be a JSON object")
        # License-excluded cases retain metadata only.
        if not isinstance(case.get("log"), str) or not case["log"].strip():
            continue
        if (not isinstance(case.get("id"), str)
                or not isinstance(case.get("expected"), dict)
                or not isinstance(case["expected"].get("category"), str)):
            raise BenchmarkError("each runnable case needs id and expected.category")
        runnable.append(case)
    skipped = len(cases) - len(runnable)
    if skipped:
        print(f"skipped {skipped} cases without usable logs in the input file")
    return runnable


def select_cases(cases: list[dict], split: str, max_cases: int) -> list[dict]:
    """Deterministic language-stratified selection (file order groups by
    language, so a plain prefix would benchmark a single language)."""
    pool = [c for c in cases if split == "all" or c.get("split") == split]
    by_language: dict[str, list[dict]] = {}
    for case in pool:
        by_language.setdefault(str(case.get("language", "unknown")), []).append(case)
    queues = [by_language[lang] for lang in sorted(by_language)]
    selected: list[dict] = []
    while len(selected) < max_cases and any(queues):
        for queue in queues:
            if queue and len(selected) < max_cases:
                selected.append(queue.pop(0))
    return selected


def _is_loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "").lower() in LOOPBACK_HOSTS


def _validate_url(url: str, what: str) -> str:
    parts = urlsplit(url)
    try:
        parts.port
    except ValueError:
        raise BenchmarkError(f"invalid {what} URL") from None
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment):
        raise BenchmarkError(f"invalid {what} URL")
    return url.rstrip("/")


def resolve_config(args, environ=None) -> dict:
    """Validate every safeguard up front; raise BenchmarkError before any I/O."""
    environ = os.environ if environ is None else environ
    provider = args.provider
    if not 1 <= args.max_cases <= HARD_MAX_CASES:
        raise BenchmarkError(f"--max-cases must be 1..{HARD_MAX_CASES}")
    if not 512 <= args.max_tokens_per_case <= HARD_MAX_TOKENS_PER_CASE:
        raise BenchmarkError(
            f"--max-tokens-per-case must be 512..{HARD_MAX_TOKENS_PER_CASE}")
    if not 512 <= args.max_total_tokens <= HARD_MAX_TOTAL_TOKENS:
        raise BenchmarkError(
            f"--max-total-tokens must be 512..{HARD_MAX_TOTAL_TOKENS}")
    if not 0 < args.timeout <= HARD_MAX_TIMEOUT:
        raise BenchmarkError(f"--timeout must be >0 and <={HARD_MAX_TIMEOUT:g}")
    delay = args.delay_seconds
    if delay is None:
        delay = DEFAULT_GEMINI_DELAY if provider == "gemini" else 0.0
    if not 0 <= delay <= HARD_MAX_DELAY:
        raise BenchmarkError(f"--delay-seconds must be 0..{HARD_MAX_DELAY:g}")
    if provider == "gemini" and delay < MIN_GEMINI_DELAY:
        raise BenchmarkError(
            f"--delay-seconds for gemini must be >={MIN_GEMINI_DELAY:g} (free-tier rate limits)")

    model = (args.model or DEFAULTS[provider][1]).strip()
    if not model or len(model) > 200 or any(ch.isspace() for ch in model):
        raise BenchmarkError("invalid --model")
    external = False
    if provider == "gemini":
        if model not in FREE_GEMINI_MODELS:
            raise BenchmarkError(
                f"model {model!r} is not on the free-tier allowlist "
                f"({', '.join(sorted(FREE_GEMINI_MODELS))}); refusing to risk a paid model")
        base_url = _validate_url(args.base_url or GEMINI_BASE_URL, "gemini")
        if base_url != GEMINI_BASE_URL:
            raise BenchmarkError(f"gemini --base-url must be {GEMINI_BASE_URL}")
        external = True
    elif provider == "ollama":
        base_url = _validate_url(
            args.base_url or environ.get("OLLAMA_BASE_URL") or OLLAMA_BASE_URL, "ollama")
        external = not _is_loopback(base_url)
        if external and not args.allow_remote_ollama:
            raise BenchmarkError(
                "remote Ollama URL blocked by default; pass --allow-remote-ollama "
                "(and TRIAGE_ALLOW_EXTERNAL=1) only if you intend logs to leave this host")
    else:  # mock
        if args.base_url:
            raise BenchmarkError("--base-url does not apply to the mock provider")
        base_url = ""
    return {
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "mode": "mock" if provider == "mock" else "real_llm",
        "external": external,
        "max_cases": args.max_cases,
        "max_tokens_per_case": args.max_tokens_per_case,
        "max_total_tokens": args.max_total_tokens,
        "delay_seconds": delay,
        "timeout": args.timeout,
        "split": args.split,
    }


def blockers(config: dict, environ=None) -> list[str]:
    """Reasons an actual (non-dry) run must not start yet."""
    environ = os.environ if environ is None else environ
    reasons = []
    if config["external"] and environ.get("TRIAGE_ALLOW_EXTERNAL") != "1":
        reasons.append("set TRIAGE_ALLOW_EXTERNAL=1 to opt in to external requests")
    if config["provider"] == "gemini" and not (
            environ.get("GEMINI_API_KEY") or environ.get("GOOGLE_API_KEY")):
        reasons.append("set GEMINI_API_KEY (or GOOGLE_API_KEY) in the environment")
    return reasons


def estimate(config: dict, cases: list[dict]) -> dict:
    input_tokens = sum(estimate_tokens(_PROMPT + "\n" + mask_secrets(c["log"]))
                       for c in cases)
    return {
        "cases": len(cases),
        "by_language": dict(sorted(Counter(
            str(c.get("language", "unknown")) for c in cases).items())),
        "estimated_input_tokens": input_tokens,
        "max_total_tokens_cap": min(config["max_total_tokens"],
                                    len(cases) * config["max_tokens_per_case"]),
        "delay_seconds_between_cases": config["delay_seconds"],
        "minimum_delay_seconds": config["delay_seconds"] * max(0, len(cases) - 1),
    }


def _percentile(values: list[float], fraction: float):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def summarize(rows: list[dict], planned: int) -> dict:
    completed = [r for r in rows if r["error_kind"] is None]
    latencies = [r["latency_ms"] for r in rows]
    return {
        "cases_planned": planned,
        "cases_attempted": len(rows),
        "cases_completed": len(completed),
        "cases_errored": len(rows) - len(completed),
        "correct": sum(r["correct"] for r in rows),
        # Errors count as wrong in the headline accuracy.
        "accuracy": (sum(r["correct"] for r in rows) / len(rows)) if rows else None,
        "accuracy_completed_only": (
            sum(r["correct"] for r in completed) / len(completed)) if completed else None,
        "latency_ms": {
            "mean": statistics.mean(latencies) if latencies else None,
            "p50": _percentile(latencies, 0.5),
            "p95": _percentile(latencies, 0.95),
        },
        "input_tokens": sum(r["input_tokens"] or 0 for r in rows),
        "output_tokens": sum(r["output_tokens"] or 0 for r in rows),
        "total_tokens": sum(r["total_tokens"] or 0 for r in rows),
        "errors_by_kind": dict(sorted(Counter(
            r["error_kind"] for r in rows if r["error_kind"]).items())),
    }


def run_benchmark(config: dict, cases: list[dict], *, transport=None,
                  sleep=time.sleep, environ=None) -> dict:
    """Run selected cases through the provider. ``transport`` is injectable
    for tests (mocked, no network); production uses the provider default."""
    environ = os.environ if environ is None else environ
    rows: list[dict] = []
    spent = 0
    aborted, abort_reason = False, None
    for index, case in enumerate(cases):
        remaining = config["max_total_tokens"] - spent
        if remaining < 512:
            aborted, abort_reason = True, "total token budget exhausted"
            break
        call_cap = min(config["max_tokens_per_case"], remaining)
        kwargs = dict(model=config["model"], timeout=config["timeout"],
                      max_retries=0,  # 429/quota must abort, never retry
                      max_tokens=call_cap,
                      allow_external=environ.get("TRIAGE_ALLOW_EXTERNAL") == "1",
                      sleep=sleep)
        if config["provider"] != "mock":
            kwargs["base_url"] = config["base_url"]
        if transport is not None:
            kwargs["transport"] = transport
        provider = Provider(config["provider"], **kwargs)
        row = {
            "id": case["id"],
            "language": case.get("language"),
            "split": case.get("split"),
            "mode": config["mode"],
            "provider": config["provider"],
            "model": config["model"],
            "expected_category": case["expected"]["category"],
            "predicted_category": None,
            "correct": False,
            "latency_ms": None,
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "token_source": None,
            "error_kind": None,
            "error": None,
        }
        start = time.perf_counter()
        try:
            result = provider.analyze(mask_secrets(case["log"]))
            row["predicted_category"] = "passed" if result is None else result.category
            row["correct"] = row["predicted_category"] == row["expected_category"]
        except ProviderError as exc:
            row["error_kind"] = exc.kind
            row["error"] = mask_secrets(str(exc))
        finally:
            row["latency_ms"] = (time.perf_counter() - start) * 1000
            if provider.usage is not None:
                row["input_tokens"], row["output_tokens"] = provider.usage
                row["total_tokens"] = sum(provider.usage)
                row["token_source"] = provider.token_source
                spent += row["total_tokens"]
        rows.append(row)
        if row["error_kind"] in ABORT_KINDS:
            aborted = True
            abort_reason = (f"{row['error_kind']} error on {case['id']}; "
                            "aborting instead of retrying (quota/rate-limit safety)")
            break
        if spent > config["max_total_tokens"]:
            aborted, abort_reason = True, "total token budget exceeded"
            break
        if (row["error_kind"] == "provider_error"
                and "token limit" in (row["error"] or "")
                and call_cap < config["max_tokens_per_case"]):
            aborted, abort_reason = True, "total token budget exhausted"
            break
        if config["delay_seconds"] and index < len(cases) - 1:
            sleep(config["delay_seconds"])
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": config["mode"],
        "mode_note": ("scripted mock, NOT a real LLM" if config["mode"] == "mock"
                      else "real LLM provider; see provider/model"),
        "provider": config["provider"],
        "model": config["model"],
        "base_url": config["base_url"] or None,
        "external": config["external"],
        "split": config["split"],
        "caps": {k: config[k] for k in ("max_cases", "max_tokens_per_case",
                                        "max_total_tokens", "delay_seconds",
                                        "timeout")},
        "aborted": aborted,
        "abort_reason": abort_reason,
        "summary": summarize(rows, len(cases)),
        "rows": rows,
    }


def write_outputs(report: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "results.json"
    csv_path = out_dir / "results.csv"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    rows = report["rows"]
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    csv_path.write_text(buf.getvalue(), encoding="utf-8")
    return json_path, csv_path


def _default_out_dir(config: dict) -> Path:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", f"{config['provider']}_{config['model']}")
    return ROOT / "benchmark_real" / "llm_results" / slug


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m triage_agent.benchmark_llm",
        description="Benchmark a real LLM (Gemini free tier or local Ollama) "
                    "on benchmark_real cases. Dry run by default; --yes executes.")
    parser.add_argument("--provider", choices=("gemini", "ollama", "mock"),
                        default="ollama",
                        help="gemini = free-tier allowlist only; ollama = local by "
                             "default; mock = offline scripted stand-in (default: ollama)")
    parser.add_argument("--model", help="default: gemini-2.5-flash / llama3.2")
    parser.add_argument("--base-url",
                        help="ollama only (loopback unless --allow-remote-ollama); "
                             "gemini endpoint is fixed")
    parser.add_argument("--allow-remote-ollama", action="store_true",
                        help="allow a non-loopback Ollama URL (also needs "
                             "TRIAGE_ALLOW_EXTERNAL=1)")
    parser.add_argument("--cases", type=Path, default=None,
                        help="cases.json (default: benchmark_real/cases.json)")
    parser.add_argument("--split", choices=("eval", "dev", "all"), default="eval")
    parser.add_argument("--max-cases", type=int, default=DEFAULT_MAX_CASES)
    parser.add_argument("--max-tokens-per-case", type=int,
                        default=DEFAULT_MAX_TOKENS_PER_CASE)
    parser.add_argument("--max-total-tokens", type=int,
                        default=DEFAULT_MAX_TOTAL_TOKENS)
    parser.add_argument("--delay-seconds", type=float, default=None,
                        help="pause between cases (gemini default 6, min 1; "
                             "ollama/mock default 0)")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="results.json/results.csv destination "
                             "(default: benchmark_real/llm_results/<provider>_<model>/)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the estimate and send nothing (the default)")
    parser.add_argument("--yes", action="store_true",
                        help="actually execute; without it this is a dry run")
    return parser


def main(argv=None, *, transport=None, sleep=time.sleep, environ=None) -> int:
    environ = os.environ if environ is None else environ
    args = build_parser().parse_args(argv)
    try:
        config = resolve_config(args, environ)
        cases = select_cases(load_cases(args.cases or default_cases_path()),
                             config["split"], config["max_cases"])
        if not cases:
            raise BenchmarkError(f"no cases in split {config['split']!r}")
    except BenchmarkError as exc:
        print(f"error: {mask_secrets(str(exc))}", file=sys.stderr)
        return 2
    est = estimate(config, cases)
    pending = blockers(config, environ)
    label = "MOCK (not a real LLM)" if config["mode"] == "mock" else "REAL LLM"
    print(f"[{label}] provider={config['provider']} model={config['model']} "
          f"split={config['split']} cases={est['cases']} {est['by_language']}")
    print(f"estimate: ~{est['estimated_input_tokens']} input tokens, "
          f"hard cap {est['max_total_tokens_cap']} total tokens "
          f"({config['max_tokens_per_case']}/case), "
          f"delay {config['delay_seconds']:g}s between cases")
    print("logs are masked before sending; keys are read from the environment only; "
          "429/quota aborts the run (no retries)")
    if config["provider"] == "gemini":
        print("warning: use a free-tier Gemini key (project without billing); "
              "a billed project can be charged beyond free quota")
    if args.dry_run or not args.yes:
        print("dry run: no requests sent, no files written")
        for reason in pending:
            print(f"before a real run: {reason}")
        print("re-run with --yes to execute")
        return 0
    if pending:
        for reason in pending:
            print(f"error: {reason}", file=sys.stderr)
        return 2
    report = run_benchmark(config, cases, transport=transport, sleep=sleep,
                           environ=environ)
    json_path, csv_path = write_outputs(report, args.out_dir or _default_out_dir(config))
    summary = report["summary"]
    accuracy = summary["accuracy"]
    print(f"attempted={summary['cases_attempted']}/{summary['cases_planned']} "
          f"accuracy={'n/a' if accuracy is None else f'{accuracy:.1%}'} "
          f"errors={summary['cases_errored']} {summary['errors_by_kind']} "
          f"tokens={summary['total_tokens']}")
    print(f"wrote {json_path} and {csv_path}")
    if report["aborted"]:
        print(f"aborted: {report['abort_reason']}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
