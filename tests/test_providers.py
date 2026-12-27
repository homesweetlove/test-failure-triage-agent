import json
from urllib.error import HTTPError, URLError

import pytest

from triage_agent.analysis import AnalysisResult
from triage_agent.llm import OpenAICompatLLM
from triage_agent.providers import Provider, ProviderError, mask_secrets

LOG = "FAILED test.py::test_one - TypeError: password=hunter2"
SECRET = "fake-key-12345"
RESULT = json.dumps(AnalysisResult(verified=True).to_dict())


def reply(text=RESULT):
    return {"choices": [{"message": {"content": text}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 200}}


@pytest.mark.parametrize("name,key,header,path", [
    ("openai", "OPENAI_API_KEY", "Authorization", "/chat/completions"),
    ("openai-compatible", "LLM_API_KEY", "Authorization", "/chat/completions"),
    ("anthropic", "ANTHROPIC_API_KEY", "x-api-key", "/messages"),
    ("gemini", "GEMINI_API_KEY", "x-goog-api-key", "/models/custom:generateContent"),
    ("gemini", "GOOGLE_API_KEY", "x-goog-api-key", "/models/custom:generateContent"),
    ("ollama", None, None, "/api/chat"),
])
def test_contract(monkeypatch, name, key, header, path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    if key:
        monkeypatch.setenv(key, SECRET)
    def transport(url, headers, body, timeout):
        assert url.endswith(path) and timeout == 7
        assert SECRET not in url + json.dumps(body)
        assert "hunter2" not in json.dumps(body)
        if header:
            assert headers[header] == ("Bearer " if header == "Authorization" else "") + SECRET
        else:
            assert "Authorization" not in headers
        if name == "gemini":
            assert "FAILED" in body["contents"][0]["parts"][0]["text"]
            return {"candidates": [{"content": {"parts": [{"text": RESULT}]}}],
                    "usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 190, "totalTokenCount": 400}}
        assert body["model"] == "custom" and "FAILED" in body["messages"][-1]["content"]
        if name == "anthropic":
            assert body["system"] and body["max_tokens"] and headers["anthropic-version"]
            return {"content": [{"text": RESULT}], "usage": {"input_tokens": 200, "output_tokens": 200}}
        if name == "ollama":
            assert body["stream"] is False and body["format"] == "json"
            return {"message": {"content": RESULT}, "prompt_eval_count": 200, "eval_count": 200}
        assert body["response_format"]["type"] == "json_object"
        return reply()
    p = Provider(name, model="custom", timeout=7, allow_external=True, transport=transport)
    assert p.analyze(LOG).verified is False
    assert p.usage == (200, 200)


def test_mock():
    p = Provider(transport=lambda *_: pytest.fail())
    assert p.analyze(LOG).category == "type_mismatch"
    assert json.loads(p.complete([]).text)["tool"] == "read_failure_log"
    assert p.cost == 0


@pytest.mark.parametrize("name", ["openai", "anthropic", "gemini", "ollama", "openai-compatible"])
def test_opt_in(monkeypatch, name):
    monkeypatch.delenv("TRIAGE_ALLOW_EXTERNAL", raising=False)
    p = Provider(name, api_key=SECRET, base_url="https://localhost.example.org", transport=lambda *_: pytest.fail())
    with pytest.raises(ProviderError, match="TRIAGE_ALLOW_EXTERNAL"):
        p.analyze(LOG)


def test_legacy_opt_in():
    with pytest.raises(ProviderError, match="TRIAGE_ALLOW_EXTERNAL"):
        OpenAICompatLLM("https://example.org", SECRET, allow_external=False).complete([])


@pytest.mark.parametrize("data", [None, {}, reply("bad"), reply("[]"), reply("{}"),
                                  reply(RESULT.replace("true", "1")), reply(RESULT.replace('"low"', '"certain"'))])
def test_invalid(data):
    with pytest.raises(ProviderError, match="invalid_response"):
        Provider("openai-compatible", transport=lambda *_: data).analyze(LOG)


@pytest.mark.parametrize("error,kind,tries", [
    (401, "auth", 1), (400, "provider_error", 1), (429, "rate_limit", 3), (503, "provider_error", 3),
    (TimeoutError(SECRET), "timeout", 3), (URLError(SECRET), "network", 3),
])
def test_retries(error, kind, tries):
    calls, delays = [], []
    def fail(*args):
        calls.append(args)
        if isinstance(error, int):
            raise HTTPError("", error, SECRET, {}, None)
        raise error
    with pytest.raises(ProviderError) as caught:
        Provider("ollama", transport=fail, sleep=delays.append).analyze(LOG)
    assert len(calls) == tries and delays == [0.25, 0.5][:tries-1]
    assert caught.value.kind == kind and SECRET not in str(caught.value)


@pytest.mark.parametrize("limit,count", [({"max_tokens": 1}, 0), ({"max_tokens": 350}, 1),
                                         ({"max_cost": 0}, 0), ({"max_cost": .00035}, 1)])
def test_limits(monkeypatch, limit, count):
    monkeypatch.setenv("TRIAGE_ALLOW_EXTERNAL", "1")
    calls = []
    p = Provider("openai", api_key=SECRET, transport=lambda *a: calls.append(a) or reply(), prices=(1, 1), **limit)
    with pytest.raises(ProviderError, match="limit"):
        p.analyze(LOG)
    assert len(calls) == count
    if count:
        assert p.cost == .0004 and p.usage == (200, 200)


def test_mask():
    value = mask_secrets('token=abc Authorization: Bearer xyz sk-secret {"password":"my pass"}')
    for word in ("abc", "xyz", "sk-secret", "my pass"):
        assert word not in value


def test_tool_result_redaction_and_retry_success():
    attempts = []
    def transport(url, headers, body, timeout):
        attempts.append(body)
        if len(attempts) == 1:
            raise TimeoutError
        return reply('{"final": {}}')
    p = Provider("openai-compatible", transport=transport, sleep=lambda _: None)
    p.complete([{"role": "tool", "content": json.dumps({"password": "secret contents", "log": "token=hidden"})}])
    assert len(attempts) == 2
    assert "secret contents" not in str(attempts) and "hidden" not in str(attempts)


@pytest.mark.parametrize("usage", [None, {}, {"prompt_tokens": -2, "completion_tokens": 50}])
def test_budget_requires_valid_usage(usage):
    data = dict(reply(), usage=usage)
    with pytest.raises(ProviderError, match="invalid_response"):
        Provider("openai-compatible", transport=lambda *_: data, max_tokens=1000).analyze(LOG)
