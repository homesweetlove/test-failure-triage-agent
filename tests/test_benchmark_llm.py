"""Real-LLM benchmark CLI tests. Transport is always mocked: no network,
no real Gemini/Ollama calls, no keys beyond fakes set via monkeypatch."""
import csv
import json
from urllib.error import HTTPError

import pytest

from triage_agent.analysis import AnalysisResult
from triage_agent.benchmark_llm import (
    BenchmarkError, build_parser, estimate, main, resolve_config, select_cases)

SECRET = "fake-gemini-key-12345"
RESULT = json.dumps(AnalysisResult(category="type_mismatch").to_dict())
LOG = "FAILED test.py::test_one - TypeError: password=hunter2 token=abc123"


def make_cases(tmp_path, n=4, category="type_mismatch"):
    cases = [{
        "id": f"case-{i}", "language": ["go", "python"][i % 2], "split": "eval",
        "log": LOG, "expected": {"category": category},
    } for i in range(n)]
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases))
    return path


def gemini_reply(usage=(200, 100)):
    return {"candidates": [{"content": {"parts": [{"text": RESULT}]}}],
            "usageMetadata": {"promptTokenCount": usage[0],
                              "candidatesTokenCount": usage[1],
                              "totalTokenCount": sum(usage)}}


def ollama_reply(usage=(200, 100)):
    return {"message": {"content": RESULT},
            "prompt_eval_count": usage[0], "eval_count": usage[1]}


def no_transport(*args):
    raise AssertionError("transport must not be called")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("TRIAGE_ALLOW_EXTERNAL", "GEMINI_API_KEY", "GOOGLE_API_KEY",
                 "OLLAMA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


def test_dry_run_is_default_and_sends_nothing(tmp_path, capsys):
    cases = make_cases(tmp_path)
    rc = main(["--provider", "gemini", "--cases", str(cases)],
              transport=no_transport, sleep=lambda _: None)
    out = capsys.readouterr().out
    assert rc == 0 and "dry run" in out and "REAL LLM" in out
    assert "TRIAGE_ALLOW_EXTERNAL=1" in out and "GEMINI_API_KEY" in out
    assert not list(tmp_path.glob("results.*"))


def test_dry_run_skips_cases_without_logs(tmp_path, capsys):
    path = make_cases(tmp_path, n=6)
    cases = json.loads(path.read_text())
    for case, log in zip(cases, [None, "", "   ", 42]):
        case["log"] = log
    del cases[4]["log"]
    path.write_text(json.dumps(cases))

    rc = main(["--provider", "mock", "--cases", str(path)], transport=no_transport)
    out = capsys.readouterr().out
    assert rc == 0
    assert "skipped 5 cases" in out
    assert "cases=1 " in out


def test_yes_without_opt_in_or_key_is_blocked(tmp_path, monkeypatch):
    cases = make_cases(tmp_path)
    args = ["--provider", "gemini", "--cases", str(cases), "--yes",
            "--out-dir", str(tmp_path / "out")]
    assert main(args, transport=no_transport) == 2  # neither opt-in nor key
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    assert main(args, transport=no_transport) == 2  # still no key
    monkeypatch.delenv("TRIAGE_ALLOW_EXTERNAL")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    assert main(args, transport=no_transport) == 2  # still no opt-in


@pytest.mark.parametrize("model", ["gemini-2.5-pro", "gemini-1.5-pro",
                                   "gpt-4o", "gemini-2.5-flash-preview-99"])
def test_non_free_gemini_models_refused(tmp_path, model):
    cases = make_cases(tmp_path)
    rc = main(["--provider", "gemini", "--model", model, "--cases", str(cases)],
              transport=no_transport)
    assert rc == 2


def test_paid_providers_not_offered():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--provider", "openai"])


def test_gemini_base_url_fixed(tmp_path):
    cases = make_cases(tmp_path)
    rc = main(["--provider", "gemini", "--base-url", "https://example.org/v1",
               "--cases", str(cases)], transport=no_transport)
    assert rc == 2


@pytest.mark.parametrize("extra,env", [
    (["--base-url", "http://192.168.1.10:11434"], {}),
    ([], {"OLLAMA_BASE_URL": "https://ollama.example.org"}),
])
def test_remote_ollama_blocked_by_default(tmp_path, monkeypatch, extra, env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    cases = make_cases(tmp_path)
    rc = main(["--provider", "ollama", "--cases", str(cases), "--yes", *extra],
              transport=no_transport)
    assert rc == 2


def test_remote_ollama_needs_both_flags(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://ollama.example.org")
    cases = make_cases(tmp_path)
    args = ["--provider", "ollama", "--cases", str(cases), "--yes",
            "--allow-remote-ollama", "--out-dir", str(tmp_path / "out")]
    assert main(args, transport=no_transport) == 2  # no external opt-in yet
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    calls = []
    rc = main(args, transport=lambda *a: calls.append(a) or ollama_reply(),
              sleep=lambda _: None)
    assert rc == 0 and len(calls) == 4


def test_gemini_run_masked_labelled_and_written(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    monkeypatch.setenv("GOOGLE_API_KEY", SECRET)  # fallback env name works
    cases = make_cases(tmp_path)
    out_dir = tmp_path / "out"
    calls, delays = [], []

    def transport(url, headers, body, timeout):
        calls.append((url, headers, body))
        assert headers["x-goog-api-key"] == SECRET
        assert SECRET not in url + json.dumps(body)
        assert "hunter2" not in json.dumps(body) and "abc123" not in json.dumps(body)
        return gemini_reply()

    rc = main(["--provider", "gemini", "--cases", str(cases), "--yes",
               "--max-cases", "3", "--out-dir", str(out_dir)],
              transport=transport, sleep=delays.append)
    assert rc == 0 and len(calls) == 3 and delays == [6.0, 6.0]
    report = json.loads((out_dir / "results.json").read_text())
    assert report["mode"] == "real_llm" and report["provider"] == "gemini"
    assert report["summary"]["accuracy"] == 1.0
    assert report["summary"]["total_tokens"] == 900
    assert report["summary"]["latency_ms"]["mean"] is not None
    assert SECRET not in (out_dir / "results.json").read_text()
    rows = list(csv.DictReader((out_dir / "results.csv").open()))
    assert len(rows) == 3 and rows[0]["mode"] == "real_llm"
    assert rows[0]["predicted_category"] == "type_mismatch"


def test_ollama_local_run_needs_no_opt_in(tmp_path):
    cases = make_cases(tmp_path, n=2)
    out_dir = tmp_path / "out"
    urls = []
    rc = main(["--provider", "ollama", "--model", "qwen2.5-coder",
               "--cases", str(cases), "--yes", "--out-dir", str(out_dir)],
              transport=lambda url, *a: urls.append(url) or ollama_reply(),
              sleep=lambda _: None)
    assert rc == 0
    assert urls == ["http://localhost:11434/api/chat"] * 2
    report = json.loads((out_dir / "results.json").read_text())
    assert report["external"] is False and report["summary"]["accuracy"] == 1.0


def test_429_aborts_without_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    cases = make_cases(tmp_path, n=5)
    out_dir = tmp_path / "out"
    calls = []

    def transport(*args):
        calls.append(args)
        if len(calls) == 2:
            raise HTTPError("", 429, "quota", {}, None)
        return gemini_reply()

    rc = main(["--provider", "gemini", "--cases", str(cases), "--yes",
               "--out-dir", str(out_dir)], transport=transport,
              sleep=lambda _: None)
    assert rc == 2 and len(calls) == 2  # no retry, remaining cases not attempted
    report = json.loads((out_dir / "results.json").read_text())
    assert report["aborted"] is True and "rate_limit" in report["abort_reason"]
    assert report["summary"]["cases_attempted"] == 2
    assert report["summary"]["errors_by_kind"] == {"rate_limit": 1}
    assert report["summary"]["accuracy"] == 0.5  # error counts as wrong


def test_total_token_budget_aborts(tmp_path):
    cases = make_cases(tmp_path, n=4)
    out_dir = tmp_path / "out"
    calls = []
    rc = main(["--provider", "ollama", "--cases", str(cases), "--yes",
               "--max-total-tokens", "2500", "--out-dir", str(out_dir)],
              transport=lambda *a: calls.append(a) or ollama_reply((1000, 1000)),
              sleep=lambda _: None)
    report = json.loads((out_dir / "results.json").read_text())
    assert rc == 2 and report["aborted"] is True
    assert "budget" in report["abort_reason"]
    assert len(calls) <= 2 and report["summary"]["cases_attempted"] <= 2


@pytest.mark.parametrize("args", [
    ["--max-cases", "0"], ["--max-cases", "106"],
    ["--max-tokens-per-case", "4097"], ["--max-total-tokens", "200001"],
    ["--timeout", "121"],
])
def test_hard_caps(tmp_path, args):
    cases = make_cases(tmp_path)
    rc = main(["--provider", "ollama", "--cases", str(cases), *args],
              transport=no_transport)
    assert rc == 2


def test_gemini_delay_floor(tmp_path):
    cases = make_cases(tmp_path)
    rc = main(["--provider", "gemini", "--cases", str(cases),
               "--delay-seconds", "0"], transport=no_transport)
    assert rc == 2


def test_mock_run_labelled_mock(tmp_path, capsys):
    cases = make_cases(tmp_path, n=2)
    out_dir = tmp_path / "out"
    rc = main(["--provider", "mock", "--cases", str(cases), "--yes",
               "--out-dir", str(out_dir)], transport=no_transport,
              sleep=lambda _: None)
    assert rc == 0 and "MOCK (not a real LLM)" in capsys.readouterr().out
    report = json.loads((out_dir / "results.json").read_text())
    assert report["mode"] == "mock" and "NOT a real LLM" in report["mode_note"]


def test_select_cases_stratified_and_estimate():
    cases = [{"id": f"{lang}-{i}", "language": lang, "split": "eval",
              "log": LOG, "expected": {"category": "unknown"}}
             for lang in ("go", "python", "rust") for i in range(5)]
    selected = select_cases(cases, "eval", 6)
    assert [c["language"] for c in selected] == ["go", "python", "rust"] * 2
    args = build_parser().parse_args(["--provider", "gemini"])
    config = resolve_config(args, environ={})
    est = estimate(config, selected)
    assert est["cases"] == 6 and est["estimated_input_tokens"] > 0
    assert est["max_total_tokens_cap"] == 6 * 2048
    with pytest.raises(BenchmarkError):
        resolve_config(build_parser().parse_args(
            ["--provider", "gemini", "--model", "gemini-2.5-pro"]), environ={})
