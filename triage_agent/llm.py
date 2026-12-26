"""Pluggable model backends.

* ``MockLLM``  -- deterministic, offline, zero-cost. It is a *scripted rule-based
  stand-in* for a model, NOT a language model. Its token counts are estimates
  (characters / 4), and every span it produces is tagged
  ``triage.token_source = "mock_estimate_chars_div_4"``.
* ``OpenAICompatLLM`` -- any OpenAI-compatible ``/chat/completions`` endpoint
  (OpenAI, local Ollama via ``http://localhost:11434/v1``, etc.). Token counts
  come from the provider's ``usage`` field.

Both speak a minimal JSON action protocol so the agent loop is identical:
    {"tool": "<name>", "arguments": {...}}   or   {"final": {...}}
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

SYSTEM_PROMPT = (
    "You are TestFailureTriageAgent. You triage a failing pytest or cargo test run. "
    "Reply with exactly one JSON object and nothing else. Either call a tool: "
    '{"tool": "<name>", "arguments": {...}} or finish: '
    '{"final": {"category": "...", "root_cause": "...", "file": "...", "line": 0, '
    '"suggested_fix": "...", "patch": {"path": "...", "old": "...", "new": "..."} or null, '
    '"confidence": "low|medium|high"}}. '
    "Tools: read_failure_log {}, parse_failure_log {log}, read_source {path, line}, run_tests {patch?}. "
    "If read_source returns an error, do not repeat the same call. Finish with a low-confidence "
    "diagnosis based on the log alone and patch=null. Always verify a patch with run_tests before finishing."
)


def estimate_tokens(text: str) -> int:
    """Crude offline estimator: ~4 characters per token. NOT a tokenizer."""
    return max(1, (len(text) + 3) // 4)


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    response_id: str | None = None
    finish_reason: str | None = None
    token_source: str = "provider_usage"


class LLMError(Exception):
    pass


def parse_action(text: str) -> dict[str, Any]:
    """Parse the model's JSON action, tolerating ```json fences."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        start, end = t.find("{"), t.rfind("}")
        if start != -1 and end > start:
            t = t[start : end + 1]
    try:
        obj = json.loads(t)
    except json.JSONDecodeError as exc:
        raise LLMError(f"model did not return valid JSON action: {exc}") from exc
    if not isinstance(obj, dict) or not ("tool" in obj or "final" in obj):
        raise LLMError("model action must contain 'tool' or 'final'")
    if ("tool" in obj) == ("final" in obj):
        raise LLMError("expected exactly one action")
    if "final" in obj and not isinstance(obj["final"], dict):
        raise LLMError("expected a final object")
    if "tool" in obj and (not isinstance(obj["tool"], str) or not isinstance(obj.get("arguments", {}), dict)):
        raise LLMError("invalid tool or arguments")
    return obj


# --------------------------------------------------------------------------
# Deterministic mock model
# --------------------------------------------------------------------------

class MockLLM:
    provider = "mock"
    model = "mock-triage-rules-v1"
    token_source = "mock_estimate_chars_div_4"
    max_source_attempts = 4  # first try + 3 retries

    def complete(self, messages: list[dict[str, str]]) -> LLMResponse:
        action = self._decide(messages)
        text = json.dumps(action)
        prompt = SYSTEM_PROMPT + "\n" + "\n".join(m["content"] for m in messages)
        return LLMResponse(
            text=text,
            input_tokens=estimate_tokens(prompt),
            output_tokens=estimate_tokens(text),
            model=self.model,
            finish_reason="stop",
            token_source=self.token_source,
        )

    # The scripted policy inspects the conversation history, like a model would.
    @staticmethod
    def _tool_results(messages: list[dict[str, str]]) -> list[dict[str, Any]]:
        out = []
        for m in messages:
            if m["role"] == "tool":
                out.append(json.loads(m["content"]))
        return out

    def _decide(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        results = self._tool_results(messages)
        if results and not results[-1].get("ok") and results[-1]["tool"] != "read_source":
            return {"final": {"category": "tool_error", "root_cause": results[-1].get("error"),
                              "patch": None, "confidence": "low"}}
        names = [r["tool"] for r in results]
        if "read_failure_log" not in names:
            return {"tool": "read_failure_log", "arguments": {}}
        if "parse_failure_log" not in names:
            log = next(r for r in results if r["tool"] == "read_failure_log")["result"]["log"]
            return {"tool": "parse_failure_log", "arguments": {"log": log}}
        parsed = next(r for r in results if r["tool"] == "parse_failure_log")["result"]
        target = parsed.get("target")
        if len(parsed.get("failed_tests", [])) > 1:
            return {"final": {"category": "multiple_failures", "root_cause": "Isolate one failing test first.",
                              "patch": None, "confidence": "low"}}
        reads = [r for r in results if r["tool"] == "read_source"]
        good_read = next((r for r in reads if r.get("ok")), None)
        if target and good_read is None and len(reads) < self.max_source_attempts:
            return {"tool": "read_source", "arguments": {"path": target["path"], "line": target["line"]}}
        runs = [r for r in results if r["tool"] == "run_tests"]
        if good_read is not None and not runs:
            patch = self._propose_patch(parsed, good_read["result"])
            if patch is not None and parsed["kind"] == "pytest":
                return {"tool": "run_tests", "arguments": {"patch": patch}}
        return {"final": self._final(parsed, good_read, runs)}

    @staticmethod
    def _propose_patch(parsed: dict[str, Any], src: dict[str, Any]) -> dict[str, Any] | None:
        target = parsed.get("target") or {}
        lines = src.get("raw_lines") or []
        ln = target.get("line")
        if not ln:
            return None
        ln -= src.get("start_line", 1) - 1
        if not 1 <= ln <= len(lines):
            return None
        old = lines[ln - 1]
        err = " ".join(e.get("message", "") for e in parsed.get("errors", []))
        m = re.search(r"(\w+)\[0\]", old)
        if "not subscriptable" in err and m:
            new = old.replace(m.group(0), m.group(1), 1)
        else:
            return None
        new = re.sub(r"\s+# BUG:.*$", "", new)
        if new == old:
            return None
        return {"path": src["resolved_path"], "old": old.strip(), "new": new.strip()}

    def _final(self, parsed, good_read, runs) -> dict[str, Any]:
        target = parsed.get("target") or {}
        errs = parsed.get("errors") or [{}]
        etype = errs[0].get("type", "unknown")
        emsg = errs[0].get("message", "")
        tests = ", ".join(parsed.get("failed_tests") or []) or "unknown test"
        if good_read is None:
            return {
                "category": "unresolved_source_lookup",
                "root_cause": f"{tests} failed with {etype}: {emsg}. Source file {target.get('path')!r} could not be read, so the cause is unconfirmed.",
                "file": target.get("path"),
                "line": target.get("line"),
                "suggested_fix": "Inspect the failing frame manually; the agent could not open the source file.",
                "patch": None,
                "confidence": "low",
            }
        patch = self._propose_patch(parsed, good_read["result"])
        verified = bool(runs and runs[-1].get("ok") and runs[-1]["result"].get("passed"))
        line_txt = ""
        ln = target.get("line")
        raw = good_read["result"].get("raw_lines") or []
        if ln:
            index = ln - good_read["result"].get("start_line", 1)
            if 0 <= index < len(raw):
                line_txt = raw[index].strip()
        return {
            "category": "invalid_subscript_on_scalar" if "not subscriptable" in emsg else f"{etype}",
            "root_cause": f"{tests} failed with {etype}: {emsg}. Line {ln} of {good_read['result']['resolved_path']} is `{line_txt}`.",
            "file": good_read["result"]["resolved_path"],
            "line": ln,
            "suggested_fix": (f"Replace `{patch['old']}` with `{patch['new']}`" if patch else "No automatic fix proposed."),
            "patch": patch,
            "verified": verified,
            "confidence": "high" if verified else "medium",
        }


# --------------------------------------------------------------------------
# OpenAI-compatible backend (stdlib only)
# --------------------------------------------------------------------------

class OpenAICompatLLM:
    token_source = "provider_usage"

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None, timeout: float = 120.0):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        self.model = model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
        self.timeout = timeout
        host = re.sub(r"^https?://", "", self.base_url).split("/")[0]
        self.provider = "ollama" if host.startswith(("localhost:11434", "127.0.0.1:11434")) else ("openai" if "openai.com" in host else host)

    def complete(self, messages: list[dict[str, str]]) -> LLMResponse:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + [
                {"role": ("user" if m["role"] == "tool" else m["role"]),
                 "content": (f"Tool result: {m['content']}" if m["role"] == "tool" else m["content"])}
                for m in messages
            ],
            "temperature": 0,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            raise LLMError(f"LLM HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"LLM connection failed: {exc.reason}") from exc
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return LLMResponse(
            text=choice["message"].get("content") or "",
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            model=data.get("model") or self.model,
            response_id=data.get("id"),
            finish_reason=choice.get("finish_reason"),
            token_source="provider_usage" if usage else "provider_usage_missing",
        )
