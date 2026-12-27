"""Offline production regressions. All provider transports are local doubles."""
import json
import subprocess
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from triage_agent import cli, tracing, verification
from triage_agent.agent import TriageAgent
from triage_agent.analysis import AnalysisResult
from triage_agent.html_report import render_html
from triage_agent.llm import LLMError, MockLLM, parse_action
from triage_agent.parsers import parse_failure_log
from triage_agent.providers import Provider, ProviderError
from triage_agent.redaction import mask_secrets, redact
from triage_agent.tools import Toolbox, ToolError


def reply(text='{"final":{}}'):
    return {"choices": [{"message": {"content": text}}]}


def test_gemini_history_and_parts():
    provider = Provider("gemini")
    messages = [dict(role=role, content=role) for role in ("user", "assistant", "user")]
    _, _, body = provider._request("system", messages, 123)
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["generationConfig"]["maxOutputTokens"] == 123
    parts = [{"thought": True, "text": "ignore"}, {"text": "a"}, {"text": "b"}]
    assert provider._decode({"candidates": [{"content": {"parts": parts}}]}, 1).text == "ab"


def test_anthropic_text_blocks():
    blocks = [{"type": "thinking"}, {"type": "text", "text": "a"}, {"text": "b"}]
    assert Provider("anthropic")._decode({"content": blocks}, 1).text == "ab"


def test_partial_usage_without_budget():
    data = dict(reply(), usage={"prompt_tokens": 1})
    provider = Provider("openai-compatible", transport=lambda *_: data)
    assert provider.complete([]).token_source == "estimate_chars_div_4"


def test_retry_after():
    delays = []

    def fail(*args):
        raise HTTPError("", 429, "", {"Retry-After": "60"}, None)

    with pytest.raises(ProviderError):
        Provider("ollama", transport=fail, sleep=delays.append).complete([])
    assert delays == [4, 4]


def test_prompt_bound():
    calls = []
    provider = Provider("openai-compatible", transport=lambda *a: calls.append(a) or reply())
    provider.complete([dict(role="user", content="x" * 500000 + "FAILED last")])
    messages = calls[0][2]["messages"]
    assert len(str(messages)) < 100000 and messages[-1]["content"].endswith("FAILED last")


def test_deep_action():
    with pytest.raises(LLMError):
        parse_action('{"final":' + '[' * 20000 + ']}')


def test_deep_response():
    data = reply('{"final":' + '[' * 1500 + '0' + ']' * 1500 + '}')
    with pytest.raises(ProviderError):
        Provider("openai-compatible", transport=lambda *_: data).complete([])


def test_redaction():
    for text in ("KEY=private", "Authorization: Token private", "eyJabc.eyJabc.private",
                 "https://name:private@host/", "password=private", "Bearer private"):
        assert "private" not in mask_secrets(text)
    assert "private" not in str(redact({"password=private": 1, "passwd": "private"}))


def test_ordinary_diagnostics():
    assert mask_secrets("basic arithmetic monkey_keynote=1 monkey: banana") == "basic arithmetic monkey_keynote=1 monkey: banana"


def test_agent_redaction(tmp_path):
    box = Toolbox(tmp_path, tmp_path / "log")
    box.log_path.write_text("E   TypeError: password=private")
    result = TriageAgent(MockLLM(), box, conversation_id="password=private").run("test")
    assert "private" not in json.dumps(result)


def test_trace_file_failure(tmp_path):
    cap = tracing.CaptureTransport(tmp_path)
    assert cap.spans == []


def test_trace_payload(tmp_path):
    path = tmp_path / "sub" / "log"
    cap = tracing.CaptureTransport(path)
    item = SimpleNamespace(type="span", payload=SimpleNamespace(json={"items": [
        {"name": "password=private", "attributes": {"token": "private"}}]}))
    cap.capture_envelope(SimpleNamespace(items=[item]))
    assert "private" not in path.read_text()


@pytest.mark.parametrize("method", ["init", "flush", "start_span"])
def test_tracing_failure(tmp_path, monkeypatch, method):
    def broken(*a, **kw):
        raise RuntimeError("tracing unavailable")

    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(tracing.sentry_sdk, method, broken)
    log = tmp_path / "log"
    log.write_text("FAILED xyz")
    result = cli.run_one("fixed", MockLLM(), tmp_path, log, tmp_path, "offline")
    assert result["diagnosis"]["category"] == "unresolved_source_lookup"


def test_cli_output_error(tmp_path, capsys):
    path = tmp_path / "file"
    path.touch()
    assert cli.main(["--out", str(path)]) == 1
    assert capsys.readouterr().err


def test_cli_bad_args(capsys):
    with pytest.raises(SystemExit) as caught:
        cli.main(["--scenario", "password=private"])
    assert caught.value.code == 2
    assert "private" not in capsys.readouterr().err


def test_duplicate_and_invalid_frame(tmp_path):
    log = "FAILED a.py::ζ\n" * 2 + "a.py:1:\nb.py:" + "1" * 5000 + ":"
    result = Toolbox(tmp_path, tmp_path).parse_log(log)
    assert result["failed_tests"] == ["a.py::ζ"] and result["target"]["line"] == 1


def test_pytest_windows_frame():
    assert parse_failure_log("src/a.py:3:\ntests\\test_a.py:4:\nFAILED test_a")["line"] == 3


@pytest.mark.parametrize("content", [b"abc\0def", b"a" * 3000000])
def test_invalid_source(tmp_path, content):
    (tmp_path / "a.py").write_bytes(content)
    with pytest.raises(ToolError):
        Toolbox(tmp_path, tmp_path).read_source("a.py")


@pytest.mark.parametrize("target", ["/tmp/test.py::f", "../test.py::f", "@file", "--help", "a.py;echo::f"])
def test_direct_target(tmp_path, monkeypatch, target):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unsafe target"))
    assert not verification._pytest(tmp_path, 1, target)["passed"]


def test_html_escape_and_multiline_secret():
    payload = '"><script>alert(1)</script>'
    report = render_html(AnalysisResult(failed_tests=[payload], unified_diff=
        "-----BEGIN PRIVATE KEY-----\nprivate\n-----END PRIVATE KEY-----"), log=payload)
    assert payload not in report and "private" not in report


def test_invalid_port():
    with pytest.raises(ValueError, match="Invalid provider URL"):
        Provider("ollama", base_url="http://localhost:99999")


def test_output_limit(monkeypatch, tmp_path):
    def run(*args, stdout=None, **kwargs):
        if stdout is None:
            return SimpleNamespace(stdout="x" * 3000000, returncode=0)
        stdout.write(b"x" * 3000000)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    assert not verification._pytest(tmp_path, 1)["passed"]


def test_huge_log(tmp_path):
    log = tmp_path / "log"
    log.write_bytes(b"x" * 3000000)
    with pytest.raises(ToolError):
        Toolbox(tmp_path, log).read_failure_log()


def test_forwarded_trace(monkeypatch):
    forwarded = []
    cap = tracing.CaptureTransport(None, SimpleNamespace(capture_envelope=forwarded.append))
    item = SimpleNamespace(type="span", payload=SimpleNamespace(json={"items": [
        {"attributes": {"message": {"value": "password=private"}}}]}))
    cap.capture_envelope(SimpleNamespace(items=[item]))
    assert "private" not in str(forwarded[0].items[0].payload.json)


def test_invalid_steps(tmp_path):
    with pytest.raises(ValueError):
        TriageAgent(MockLLM(), Toolbox(tmp_path, tmp_path), max_steps=float("inf"))


def test_extra_redaction():
    for text in ('password="my \\"escaped\\" private"', "AUTHORIZATION=Token private",
                 "https://a:b@private@host/", "Basic private"):
        assert "private" not in mask_secrets(text)


def test_large_whitespace(tmp_path):
    assert parse_failure_log("\n" * 5000 + "2 passed")["passed"]
    line = "FAILED x" + " " * 10000 + "y - reason"
    assert Toolbox(tmp_path, tmp_path).parse_log(line)["failed_tests"] == [line[7:-9]]


@pytest.mark.parametrize("data", [{"choices": []}, reply(""), {"choices": [{"message": {}}]}])
def test_empty_completion(data):
    with pytest.raises(ProviderError, match="invalid_response"):
        Provider("openai-compatible", transport=lambda *_: data).complete([])


@pytest.mark.parametrize("provider", ["openai", "anthropic", "gemini"])
def test_missing_credentials(monkeypatch, provider):
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(ProviderError, match="missing API key"):
        Provider(provider, allow_external=True, transport=lambda *_: pytest.fail()).complete([])


def test_compatible_defaults(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:9000/custom///")
    calls = []
    provider = Provider("openai-compatible", transport=lambda *a: calls.append(a) or reply())
    provider.complete([])
    url, _, body, timeout = calls[0]
    assert url == "http://localhost:9000/custom/chat/completions"
    assert timeout == 30 and body["model"] == "local" and body["max_tokens"] == 4096
    assert "temperature" not in body and not body.get("stream")
    assert Provider("openai-compatible", base_url="http://localhost/").base_url == "http://localhost"


def test_http_reader(monkeypatch):
    import io
    import urllib.request

    for payload in (b"bad", b" " * 3000000 + json.dumps(reply()).encode()):
        opener = SimpleNamespace(open=lambda req, timeout: io.BytesIO(payload))
        monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)
        with pytest.raises(ProviderError, match="invalid_response"):
            Provider("openai-compatible").complete([])


def test_symlink_escape(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (tmp_path / "outside.py").touch()
    (repo / "link.py").symlink_to(tmp_path / "outside.py")
    with pytest.raises(ToolError):
        Toolbox(repo, tmp_path).read_source("link.py")


def test_cli_malformed_input(tmp_path, capsys):
    path = tmp_path / "log"
    for data in (b"", b'{"test":', b'<!DOCTYPE x [<!ENTITY a "value">]><x>&a;</x>', b"\xff"):
        path.write_bytes(data)
        assert cli.main(["analyze", "--log", str(path), "--format", "json"]) == 0
        assert not json.loads(capsys.readouterr().out)["verified"]


def test_impossible_usage():
    data = dict(reply(), usage={"prompt_tokens": 10**400, "completion_tokens": 1})
    provider = Provider("openai-compatible", base_url="https://example.invalid",
                        allow_external=True, prices=(1., 1.), transport=lambda *_: data)
    with pytest.raises(ProviderError, match="invalid_response"):
        provider.complete([])


def test_deep_prompt():
    provider = Provider("openai-compatible", transport=lambda *_: pytest.fail())
    with pytest.raises(ProviderError):
        provider.complete([dict(role="user", content="[" * 1500 + "0" + "]" * 1500)])


def test_password_aliases():
    assert "private" not in mask_secrets("DB_PASS=private pwd=private")
    assert "private" not in str(redact({"DB_PASS": "private", "pwd": "private"}))
