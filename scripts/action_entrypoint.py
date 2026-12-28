"""Best-effort GitHub Actions reporting. No agent tools or repository imports."""
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from triage_agent.tools import _read_file
from triage_agent.advice import diagnose
from triage_agent.analysis import AnalysisResult
from triage_agent.providers import Provider
from triage_agent.redaction import mask_secrets, redact
from triage_agent.report import render_json, render_markdown

MARKER = "<!-- test-failure-triage-agent -->"


def comment(report, runner=subprocess.run):
    if os.getenv("INPUT_PR_COMMENT", "").lower() != "true" or os.getenv("GITHUB_EVENT_NAME") != "pull_request":
        return
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pr = event["pull_request"]
    repo = os.environ["GITHUB_REPOSITORY"]
    head = pr["head"].get("repo") or {}
    if head.get("fork") or head.get("full_name") != repo:
        return

    def api(*args, body=None):
        result = runner(["gh", "api", *args], input=body, text=True, check=True,
                        capture_output=True, timeout=20)
        return result.stdout

    endpoint = f"repos/{repo}/issues"
    thread = f"{endpoint}/{int(event['number'])}/comments"
    pages = json.loads(api("--paginate", "--slurp", thread))
    body = json.dumps({"body": MARKER + "\n" + report[:64000]})
    for page in pages:
        for item in page:
            if (item["user"]["login"] == "github-actions[bot]"
                    and (item.get("body") or "").startswith(MARKER)):
                api("-X", "PATCH", f"{endpoint}/comments/{int(item['id'])}", "--input", "-", body=body)
                return
    api("-X", "POST", thread, "--input", "-", body=body)


def analyze(seconds):
    secrets = [v for k, v in os.environ.items() if k.upper().endswith(("_KEY", "_TOKEN", "_SECRET"))]
    path = Path(os.environ["INPUT_TEST_LOG"])
    log = mask_secrets(_read_file(path, log=True), *secrets)
    if not log.strip():
        raise ValueError("Empty log")
    budget = os.getenv("INPUT_MAX_COST_USD")
    prices = os.getenv("TRIAGE_PRICES_USD_PER_MILLION")
    provider = Provider(os.getenv("INPUT_PROVIDER") or "mock", model=os.getenv("INPUT_MODEL"),
                        timeout=seconds, max_retries=0, max_cost=float(budget) if budget else None,
                        prices=tuple(map(float, prices.split(","))) if prices else None)
    result, advice = diagnose(log, provider, os.getenv("INPUT_MODE") or "direct")
    if result:
        result = AnalysisResult.from_dict(redact(result.to_dict(), *secrets))
        result.verified = False
    return result, redact(advice, *secrets)


def append(variable, text):
    if os.getenv(variable):
        with open(os.environ[variable], "a", encoding="utf-8") as stream:
            stream.write(text + "\n")


def deadline(*_):
    raise TimeoutError


def main():
    category, path, status = "unknown", "", "none"
    try:
        fmt = os.getenv("INPUT_REPORT_FORMAT") or "both"
        seconds = float(os.getenv("INPUT_TIMEOUT_MINUTES") or 5) * 60
        if fmt not in ("markdown", "json", "both") or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Invalid action inputs")
        if hasattr(signal, "setitimer"):
            signal.signal(signal.SIGALRM, deadline)
            signal.setitimer(signal.ITIMER_REAL, seconds)
        result, advice = analyze(seconds)
        status = advice["status"] if advice else "none"
        category = result.category if result else "none"
        md, data = render_markdown(result, advice=advice), render_json(result, advice=advice)
        directory = Path(tempfile.mkdtemp(prefix="triage-", dir=os.getenv("RUNNER_TEMP")))
        (directory / "report.md").write_text(md, encoding="utf-8")
        (directory / "report.json").write_text(data, encoding="utf-8")
        path = str(directory / ("report.json" if fmt == "json" else "report.md"))
        summary = md if fmt != "json" else ""
        if fmt != "markdown":
            summary += "\n## JSON report\n\n" + textwrap.indent(data, "    ")
        append("GITHUB_STEP_SUMMARY", summary[:240000])
        try:
            comment(md)
        except Exception:
            print("PR comment unavailable.")
    except Exception:
        print("Triage unavailable. Preserving the test result.")
        try:
            append("GITHUB_STEP_SUMMARY", "## Test failure analysis unavailable\n\nCheck the log and provider settings.")
        except OSError:
            pass
    finally:
        if hasattr(signal, "setitimer"):
            signal.setitimer(signal.ITIMER_REAL, 0)
        try:
            append("GITHUB_OUTPUT", f"report-path={path}\ncategory={category}\nverified=false\nadvice-status={status}")
        except OSError:
            print("Could not write action outputs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
