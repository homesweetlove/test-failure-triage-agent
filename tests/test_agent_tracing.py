"""Agent outcomes + the exact gen_ai.* spans emitted by the real sentry-sdk.

Spans are captured through a custom sentry_sdk Transport, i.e. from the SDK's
own envelope output. SENTRY_DSN is unset, so nothing is sent to Sentry Cloud.
"""
import json
from pathlib import Path

import pytest
import sentry_sdk

from triage_agent import tracing
from triage_agent.agent import AGENT_NAME, TriageAgent
from triage_agent.llm import MockLLM, parse_action, LLMError
from triage_agent.verification import VerificationPolicy
from triage_agent.tools import Toolbox

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT / "examples" / "sample_repo"
LOG = ROOT / "examples" / "pytest_failure.log"
TASK = "Triage the failing test run."


def run(scenario, tmp_path):
    cap = tracing.init_tracing(tmp_path / f"{scenario}.jsonl")
    box = Toolbox(REPO, LOG, scenario, policy=VerificationPolicy(trusted_local=True))
    res = TriageAgent(MockLLM(), box, conversation_id=f"t-{scenario}").run(TASK)
    tracing.flush()
    spans = [s for s in cap.spans if s["trace_id"] == res["trace_id"]]
    return res, spans, cap


def by_op(spans, op):
    return [s for s in spans if s["op"] == op]


def test_fixed_scenario_diagnoses_and_verifies(tmp_path):
    res, spans, _ = run("fixed", tmp_path)
    assert res["verification"]["passed"] is True
    d = res["diagnosis"]
    assert d["file"] == "src/calc.py" and d["line"] == 5
    assert d["patch"]["new"] == "return a + b"
    assert res["stats"]["tool_errors"] == 0 and res["stats"]["retries"] == 0


def test_buggy_scenario_retry_loop_and_unverified(tmp_path):
    res, spans, _ = run("buggy", tmp_path)
    assert res["verification"]["passed"] is False
    assert res["diagnosis"]["category"] == "unresolved_source_lookup"
    assert res["diagnosis"]["patch"] is None
    reads = [s for s in by_op(spans, "gen_ai.execute_tool") if s["attributes"]["gen_ai.tool.name"] == "read_source"]
    assert len(reads) == 4  # first attempt + 3 retries
    assert all(s["status"] != "ok" for s in reads)
    assert all(s["attributes"]["error.type"] == "FileNotFound" for s in reads)
    assert sum(1 for s in reads if s["attributes"]["triage.retry_of_failed_call"]) == 3
    assert res["stats"]["retries"] == 3


def test_buggy_uses_more_model_calls_and_mock_tokens(tmp_path):
    b, _, _ = run("buggy", tmp_path)
    f, _, _ = run("fixed", tmp_path)
    assert b["stats"]["llm_calls"] > f["stats"]["llm_calls"]
    assert b["stats"]["input_tokens"] > f["stats"]["input_tokens"]
    assert b["stats"]["token_source"] == f["stats"]["token_source"] == "mock_estimate_chars_div_4"


@pytest.mark.parametrize("scenario", ["buggy", "fixed"])
def test_agent_span_structure_and_attributes(scenario, tmp_path):
    res, spans, _ = run(scenario, tmp_path)
    agents = by_op(spans, "gen_ai.invoke_agent")
    assert len(agents) == 1
    agent = agents[0]
    a = agent["attributes"]
    assert agent["name"] == f"invoke_agent {AGENT_NAME}"
    assert a["gen_ai.operation.name"] == "invoke_agent"
    assert a["gen_ai.agent.name"] == AGENT_NAME
    assert a["gen_ai.conversation.id"] == f"t-{scenario}"
    assert a["triage.scenario"] == scenario

    chats = by_op(spans, "gen_ai.chat")
    tools = by_op(spans, "gen_ai.execute_tool")
    assert len(chats) == res["stats"]["llm_calls"]
    assert len(tools) == res["stats"]["tool_calls"]
    for c in chats:
        ca = c["attributes"]
        assert c["parent_span_id"] == agent["span_id"]
        assert c["name"] == "chat mock-triage-rules-v1"
        assert ca["gen_ai.operation.name"] == "chat"
        assert ca["gen_ai.request.model"] == "mock-triage-rules-v1"
        assert ca["gen_ai.response.model"] == "mock-triage-rules-v1"
        assert ca["gen_ai.provider.name"] == "mock"
        assert ca["gen_ai.agent.name"] == AGENT_NAME
        assert isinstance(ca["gen_ai.usage.input_tokens"], int) and ca["gen_ai.usage.input_tokens"] > 0
        assert isinstance(ca["gen_ai.usage.output_tokens"], int) and ca["gen_ai.usage.output_tokens"] > 0
        assert ca["triage.token_source"] == "mock_estimate_chars_div_4"
        json.loads(ca["gen_ai.input.messages"])
        json.loads(ca["gen_ai.output.messages"])
    for t in tools:
        ta = t["attributes"]
        assert t["parent_span_id"] == agent["span_id"]
        assert t["name"] == f"execute_tool {ta['gen_ai.tool.name']}"
        assert ta["gen_ai.operation.name"] == "execute_tool"
        assert ta["gen_ai.agent.name"] == AGENT_NAME
        json.loads(ta["gen_ai.tool.call.arguments"])
    # model and tool spans are siblings, and each chat span ends before the next tool starts
    assert len(by_op(spans, "triage.verify")) == 1


def test_spans_written_to_jsonl_by_transport(tmp_path):
    res, spans, cap = run("fixed", tmp_path)
    lines = [json.loads(l) for l in (tmp_path / "fixed.jsonl").read_text().splitlines()]
    assert len(lines) == len(cap.spans) > 0
    assert {s["op"] for s in lines} >= {"gen_ai.invoke_agent", "gen_ai.chat", "gen_ai.execute_tool"}


def test_no_dsn_means_local_only(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert tracing.sentry_cloud_enabled() is False
    cap = tracing.init_tracing(None)
    assert cap.forward is None


def test_parse_action_variants():
    assert parse_action('{"tool": "read_source", "arguments": {"path": "a"}}')["tool"] == "read_source"
    assert parse_action('```json\n{"final": {"x": 1}}\n```')["final"] == {"x": 1}
    with pytest.raises(LLMError):
        parse_action("I think the bug is...")


def test_trace_omits_source_body(tmp_path):
    _, spans, _ = run("fixed", tmp_path)
    assert "return a + b[0]" not in json.dumps(spans)


def test_cli_exit_codes(tmp_path, monkeypatch):
    from triage_agent.cli import main
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert main(["--scenario", "buggy", "--out", str(tmp_path)]) == 1
    assert main(["--demo", "--out", str(tmp_path)]) == 0


def test_flush_waits_for_local_delivery(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import threading

    cap = tracing.CaptureTransport(tmp_path / "record.jsonl")
    monkeypatch.setattr(tracing, "_transport", cap)
    monkeypatch.setattr(sentry_sdk, "flush", lambda timeout: None)
    cap._pending_runs.add("wanted")
    assert not cap.wait_for_runs(timeout=0)
    cap._pending_runs.add("wanted")
    item = SimpleNamespace(type="span", payload=SimpleNamespace(json={
        "items": [{"name": "triage.run", "trace_id": "wanted"}]}))
    worker = threading.Timer(0.03, cap.capture_envelope, [SimpleNamespace(items=[item])])
    worker.start()
    try:
        tracing.flush()
        assert json.loads(cap.jsonl_path.read_text())["trace_id"] == "wanted"
        assert cap.wait_for_runs(timeout=0)
    finally:
        worker.join()
