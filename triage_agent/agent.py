"""The agent loop, instrumented with Sentry AI Agent Tracing spans.

Span tree (per Sentry manual instrumentation, Python SDK 3.x):

    triage.run                          (segment / transaction)
    └── invoke_agent TestFailureTriageAgent      op=gen_ai.invoke_agent
        ├── chat <model>                         op=gen_ai.chat
        ├── execute_tool <tool>                  op=gen_ai.execute_tool
        ├── ...
        └── verify_fix                  (plain span, deterministic verification)
"""
from __future__ import annotations

import json
import time
import uuid
from contextlib import suppress
from typing import Any

import sentry_sdk.ai

from .llm import LLMError, SYSTEM_PROMPT, parse_action
from .redaction import mask_secrets, redact
from .tracing import start_span
from .tools import TOOL_DEFINITIONS, ToolError, Toolbox

AGENT_NAME = "TestFailureTriageAgent"


def _msg(role: str, text: str) -> dict[str, Any]:
    return {"role": role, "parts": [{"type": "text", "content": f"<{len(text)} chars>"}]}


class TriageAgent:
    def __init__(self, llm, toolbox: Toolbox, max_steps: int = 12, conversation_id: str | None = None):
        self.llm = llm
        self.toolbox = toolbox
        if type(max_steps) is not int or max_steps < 0:
            raise ValueError("expected a nonnegative step limit")
        self.max_steps = max_steps
        self.conversation_id = mask_secrets(conversation_id or f"triage-{uuid.uuid4().hex[:12]}", getattr(llm, "api_key", ""))

    def run(self, task: str) -> dict[str, Any]:
        with suppress(Exception):
            sentry_sdk.ai.set_conversation_id(self.conversation_id)
        messages: list[dict[str, str]] = [{"role": "user", "content": task}]
        model = mask_secrets(getattr(self.llm, "model", "unknown"))
        stats: dict[str, Any] = {
            "llm_calls": 0, "tool_calls": 0, "tool_errors": 0, "retries": 0,
            "input_tokens": 0, "output_tokens": 0, "llm_errors": 0,
            "token_source": getattr(self.llm, "token_source", "unknown"),
        }
        last_failed_call: tuple[str, str] | None = None
        final: dict[str, Any] | None = None
        checked_patch = checked_result = None
        steps = 0
        t0 = time.perf_counter()

        with start_span(name="triage.run", attributes={"sentry.op": "agent.run", "triage.scenario": self.toolbox.scenario}) as root:
            with start_span(
                name=f"invoke_agent {AGENT_NAME}",
                attributes={
                    "sentry.op": "gen_ai.invoke_agent",
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": AGENT_NAME,
                    "gen_ai.system_instructions": SYSTEM_PROMPT,
                    "gen_ai.tool.definitions": json.dumps(TOOL_DEFINITIONS),
                    "gen_ai.input.messages": json.dumps([_msg("user", task)]),
                    "triage.scenario": self.toolbox.scenario,
                    "triage.llm_backend": getattr(self.llm, "provider", "unknown"),
                },
            ) as agent_span:
                while steps < self.max_steps:
                    steps += 1
                    try:
                        action_text = self._chat(messages, model, stats)
                        action = parse_action(action_text)
                    except LLMError as exc:
                        stats["llm_errors"] += 1
                        final = {"category": "llm_error", "root_cause": str(exc), "confidence": "low", "patch": None}
                        break
                    messages.append({"role": "assistant", "content": action_text})
                    if "final" in action:
                        final = action["final"]
                        break
                    name = mask_secrets(str(action.get("tool")))
                    args = action.get("arguments") or {}
                    if self.toolbox.scenario != "buggy" and last_failed_call == (name, json.dumps(args, sort_keys=True)):
                        final = {"category": "repeated_tool_failure", "root_cause": f"{name} already failed with these arguments",
                                 "confidence": "low", "patch": None}
                        break
                    result, ok = self._tool(name, args, last_failed_call, stats)
                    if name == "run_tests" and ok and args.get("patch") is not None:
                        checked_patch, checked_result = args["patch"], result["result"]
                    if not ok and last_failed_call == (name, json.dumps(args, sort_keys=True)):
                        stats["retries"] += 1
                    last_failed_call = None if ok else (name, json.dumps(args, sort_keys=True))
                    messages.append({"role": "tool", "content": json.dumps({"tool": name, "ok": ok, **result})})
                else:
                    final = {"category": "max_steps_exceeded", "root_cause": f"no final answer within {self.max_steps} steps", "confidence": "low", "patch": None}

                verification = self._verify(final or {}, checked_patch, checked_result)
                if final is not None:
                    final["verified"] = verification["passed"]
                    if not verification["passed"]:
                        final["confidence"] = "low"
                agent_span.set_attribute("gen_ai.output.messages", json.dumps([_msg("assistant", json.dumps(final))]))
                agent_span.set_attribute("gen_ai.usage.input_tokens", stats["input_tokens"])
                agent_span.set_attribute("gen_ai.usage.output_tokens", stats["output_tokens"])
                agent_span.set_attribute("triage.tool_calls", stats["tool_calls"])
                agent_span.set_attribute("triage.tool_errors", stats["tool_errors"])
                agent_span.set_attribute("triage.retries", stats["retries"])
                agent_span.set_attribute("triage.token_source", stats["token_source"])
                agent_span.set_attribute("triage.verified", bool(verification.get("passed")))
            root.set_attribute("triage.verified", bool(verification.get("passed")))
            trace_id = root.trace_id

        wall_ms = round((time.perf_counter() - t0) * 1000, 3)
        return redact({
            "scenario": self.toolbox.scenario,
            "llm_backend": getattr(self.llm, "provider", "unknown"),
            "model": model,
            "conversation_id": self.conversation_id,
            "trace_id": trace_id,
            "steps": steps,
            "diagnosis": final,
            "verification": verification,
            "stats": stats,
            "wall_ms": wall_ms,
        }, getattr(self.llm, "api_key", ""))

    # ------------------------------------------------------------------
    def _chat(self, messages, model, stats) -> str:
        with start_span(
            name=f"chat {model}",
            attributes={
                "sentry.op": "gen_ai.chat",
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": model,
                "gen_ai.provider.name": getattr(self.llm, "provider", "unknown"),
                "gen_ai.agent.name": AGENT_NAME,
                "gen_ai.input.messages": json.dumps([
                    _msg("tool" if m["role"] == "tool" else m["role"], m["content"]) for m in messages
                ]),
            },
        ) as span:
            stats["llm_calls"] += 1
            try:
                resp = self.llm.complete(messages)
            except Exception as exc:
                span.mark_error()
                span.set_attribute("error.type", type(exc).__name__)
                raise
            span.set_attribute("gen_ai.response.model", resp.model)
            if resp.response_id:
                span.set_attribute("gen_ai.response.id", resp.response_id)
            if resp.finish_reason:
                span.set_attribute("gen_ai.response.finish_reasons", json.dumps([resp.finish_reason]))
            span.set_attribute("gen_ai.output.messages", json.dumps([_msg("assistant", resp.text)]))
            span.set_attribute("gen_ai.usage.input_tokens", resp.input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", resp.output_tokens)
            span.set_attribute("triage.token_source", resp.token_source)
            stats["input_tokens"] += resp.input_tokens
            stats["output_tokens"] += resp.output_tokens
            stats["token_source"] = resp.token_source
            return resp.text

    def _tool(self, name, args, last_failed_call, stats):
        stats["tool_calls"] += 1
        key = (name, json.dumps(args, sort_keys=True))
        with start_span(
            name=f"execute_tool {name}",
            attributes={
                "sentry.op": "gen_ai.execute_tool",
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.agent.name": AGENT_NAME,
                "gen_ai.tool.name": name,
                "gen_ai.tool.call.arguments": json.dumps(_redact_args(args)),
                "triage.retry_of_failed_call": last_failed_call == key,
            },
        ) as span:
            try:
                result = self.toolbox.call(name, args)
            except ToolError as exc:
                stats["tool_errors"] += 1
                span.mark_error()
                span.set_attribute("error.type", exc.error_type)
                span.set_attribute("sentry.status.message", exc.error_type)
                return {"error": str(exc), "error_type": exc.error_type}, False
            span.set_attribute("gen_ai.tool.call.result", json.dumps(_summarize(name, result))[:4000])
            return {"result": result}, True

    def _verify(self, final: dict[str, Any], checked_patch=None, checked_result=None) -> dict[str, Any]:
        """Deterministic post-check, independent of the model's own claims."""
        patch = final.get("patch") if isinstance(final, dict) else None
        with start_span(name="verify_fix", attributes={"sentry.op": "triage.verify", "triage.patch_proposed": bool(patch)}) as span:
            # Reuse only this run's independent pipeline result for the exact proposal.
            if checked_result is not None and patch == checked_patch:
                out = checked_result
            else:
                out = self.toolbox.verify_patch(patch)
            span.set_attribute("triage.verified", out["passed"])
            if not out["passed"]:
                span.set_attribute("triage.verify_reason", mask_secrets(str(out.get("reason") or "suite failed")))
            return out


def _redact_args(args: dict[str, Any]) -> dict[str, Any]:
    return {"argument_count": len(args)}


def _summarize(name: str, result: dict[str, Any]) -> dict[str, Any]:
    """Keep source, failure logs and patch bodies out of tool spans."""
    return {k: result[k] for k in ("line_count", "passed", "applied", "exit_code", "kind") if k in result}
