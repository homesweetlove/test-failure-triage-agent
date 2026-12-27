import json

import pytest

from triage_agent.advice import diagnose
from triage_agent.analysis import analyze_log
from triage_agent.providers import Provider
from triage_agent.report import render_json, render_markdown
from triage_agent.html_report import render_html

LOG = "E   TypeError: unsupported operand\nFAILED test.py::test_x - TypeError: unsupported operand"
OK = {"explanation": "An operand has the wrong type.", "next_step": "Check the two operands."}


def fake(value=OK, calls=None, **limits):
    def send(url, headers, body, timeout):
        if calls is not None:
            calls.append(body)
        if isinstance(value, Exception):
            raise value
        return {"choices": [{"message": {"content": json.dumps(value)}}]}
    return Provider("openai-compatible", base_url="http://127.0.0.1:8080/v1",
                    api_key="test-local-credential", max_retries=0, transport=send, **limits)


def test_hybrid_immutable_and_masked():
    calls = []
    log = LOG + "\npassword=hidden-token\ntest-local-credential"
    base, advice = diagnose(log, fake(calls=calls), "hybrid")
    assert base == analyze_log(LOG + "\npassword=[REDACTED]\n[REDACTED]")
    assert advice["status"] == "available" and advice["evidence"] == LOG.splitlines()[0]
    assert len(calls) == 1
    for secret in ("hidden-token", "test-local-credential"):
        assert secret not in str(calls) + render_json(base, advice=advice)
    assert not base.verified and base.unified_diff is None


@pytest.mark.parametrize("bad", [dict(OK, category="timeout"), dict(OK, verified=True),
    dict(OK, next_step="One concrete diagnostic check"), dict(OK, line=True), dict(OK, line=3), dict(OK, line=1.0),
    dict(OK, next_step=" "), dict(OK, explanation="x"*1001), None, [], "bad",
    dict(OK, next_step="\ud800"), dict(OK, explanation="a\x00b")])
def test_invalid_advice_is_discarded(bad):
    result, advice = diagnose(LOG, fake(bad), "hybrid")
    assert result == analyze_log(LOG)
    assert advice == {"status": "fallback", "reason": "invalid_response"}


def test_no_requests_on_pass_mock_or_confident_selective():
    calls = []
    assert diagnose("3 passed", fake(calls=calls), "hybrid") == (None, None)
    assert diagnose(LOG, Provider(), "hybrid")[1]["status"] == "disabled"
    assert diagnose(LOG, fake(calls=calls), "selective")[1]["status"] == "skipped"
    assert not calls
    assert diagnose("opaque failure", fake(calls=calls), "selective")[1]["status"] == "available"
    assert len(calls) == 1


def test_external_consent_and_limits(monkeypatch):
    monkeypatch.delenv("TRIAGE_ALLOW_EXTERNAL", raising=False)
    for model in [Provider("openai", api_key="dummy", transport=lambda *_:pytest.fail()),
                  fake(max_tokens=1), fake(TimeoutError("hidden-token"))]:
        result, advice = diagnose(LOG, model, "hybrid")
        assert result == analyze_log(LOG) and advice["status"] == "fallback"
        assert "hidden-token" not in str(advice)


def test_reports_escape_and_separate_advice():
    result, advice = diagnose(LOG, fake(dict(OK, explanation="<script>bad()</script>\n## Title")), "hybrid")
    assert json.loads(render_json(result, advice=advice))["advice"] == advice
    assert "\n## Title" not in render_markdown(result, advice=advice)
    assert "<script>bad()" not in render_html(result, advice=advice)
    assert "advice" not in json.loads(render_json(result))


def test_diagnostic_is_chosen_by_parser():
    log = "def test_something():\n" + "other context\n"*26 + LOG
    calls = []
    _, advice = diagnose(log, fake(calls=calls), "hybrid")
    assert advice["line"] == 28 and advice["evidence"] == LOG.splitlines()[0]
    assert "def test_something" not in str(calls)


def test_cli_offline_and_fallback(tmp_path, capsys, monkeypatch):
    from triage_agent.cli import main
    monkeypatch.delenv("TRIAGE_ALLOW_EXTERNAL", raising=False)
    path = tmp_path / "log"
    path.write_text(LOG)
    args = ["analyze", "--mode", "hybrid", "--provider", "openai", "--log", str(path)]
    for fmt in ["json", "markdown", "html"]:
        assert main(args + ["--format", fmt]) == 0
        text = capsys.readouterr().out
        assert "fallback" in text and "auth" in text and "test_x" in text


def test_replay_all_available_cases_without_reclassification():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "benchmark_real"
    for file in (root / "cases.json", root / "holdout2" / "cases.json"):
        for case in json.loads(file.read_text(encoding="utf-8")):
            if not case["log"]:
                continue
            base = analyze_log(case["log"])
            actual, advice = diagnose(case["log"], fake(), "selective")
            assert actual == base
            if base:
                expected = "available" if base.confidence == "low" or base.category == "unknown" else "skipped"
                assert advice["status"] == expected


def test_advice_benchmark_dry_run_and_network_boundary(monkeypatch, capsys):
    from scripts.benchmark_advice import main
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1")
    main(["--model", "example"])
    data = json.loads(capsys.readouterr().out)
    assert data == dict(dry_run=True, cases=35, requests_sent=0, planned=14)
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    with pytest.raises(SystemExit):
        main(["--model", "example", "--yes"])


def test_benchmark_no_raw_text():
    from scripts.benchmark_advice import replay
    report = replay([{"id": "sample", "log": LOG}], fake(), "hybrid")
    assert report["attempts"] == 1 and report["status_counts"] == {"available": 1}
    assert "unsupported operand" not in str(report) and OK["explanation"] not in str(report)
