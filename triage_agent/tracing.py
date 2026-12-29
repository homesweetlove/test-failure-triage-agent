"""Sentry AI Agent Tracing setup and a local span-capture transport.

* If ``SENTRY_DSN`` is set, spans are sent to that Sentry project by the normal
  HTTP transport (and ALSO copied to a local JSONL file for inspection).
* If ``SENTRY_DSN`` is unset, the SDK still runs for real, but its transport is
  replaced by :class:`CaptureTransport`, which only records envelopes locally.
  Nothing leaves the machine in that mode, and a local file is NOT a Sentry
  Cloud trace.

The captured records are the exact span payloads produced by ``sentry-sdk``
(streamed span envelope items, SDK 3.x format).
"""
from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

import sentry_sdk
from sentry_sdk.transport import HttpTransport, Transport

from .redaction import redact

# Placeholder DSN used ONLY when SENTRY_DSN is unset. It is never contacted:
# the capture transport does not perform network I/O.
_LOCAL_PLACEHOLDER_DSN = "https://local@localhost.invalid/0"


def _attr_value(v: Any) -> Any:
    if isinstance(v, dict) and "value" in v:
        return v["value"]
    return v


class CaptureTransport(Transport):
    """Records every envelope item locally; optionally forwards to Sentry."""

    def __init__(self, jsonl_path: Path | None, forward: Transport | None = None):
        super().__init__()
        self.jsonl_path = Path(jsonl_path) if jsonl_path else None
        self.forward = forward
        self.spans: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._written = threading.Condition(self._lock)
        self._pending_runs: set[str] = set()
        if self.jsonl_path:
            try:
                self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
                self.jsonl_path.write_text("")
            except OSError:
                self.jsonl_path = None

    def capture_envelope(self, envelope) -> None:
        records = []
        for item in envelope.items:
            payload = item.payload.json
            if self.forward is not None and isinstance(payload, dict):
                item.payload.json = redact(payload)
                item.payload.bytes = None  # Discard any serialized copy of the original.
            if item.type == "span" and isinstance(payload, dict):
                for raw in payload.get("items", []):
                    records.append(self._span_record(raw))
            elif item.type in ("transaction", "event") and isinstance(payload, dict):
                with self._lock:
                    self.events.append({"type": item.type, "event_id": payload.get("event_id")})
        records = [redact(r) for r in records if r]
        with self._lock:
            self.spans.extend(records)
            if self.jsonl_path and records:
                with suppress(OSError), self.jsonl_path.open("a") as fh:
                    for r in records:
                        fh.write(json.dumps(r, default=str) + "\n")
            for record in records:
                if record["name"] == "triage.run":
                    self._pending_runs.discard(record["trace_id"])
            self._written.notify_all()
        if self.forward is not None:
            with suppress(Exception):
                self.forward.capture_envelope(envelope)

    @staticmethod
    def _span_record(raw: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            return None
        attrs = {k: _attr_value(v) for k, v in (raw.get("attributes") or {}).items()}
        start = raw.get("start_timestamp")
        end = raw.get("end_timestamp")
        return {
            "trace_id": raw.get("trace_id"),
            "span_id": raw.get("span_id"),
            "parent_span_id": raw.get("parent_span_id"),
            "name": raw.get("name"),
            "op": attrs.get("sentry.op"),
            "status": raw.get("status"),
            "is_segment": raw.get("is_segment", False),
            "start_timestamp": start,
            "end_timestamp": end,
            "duration_ms": round((end - start) * 1000, 3) if start is not None and end is not None else None,
            "attributes": attrs,
        }

    def wait_for_runs(self, timeout=1.0):
        # The SDK can remove a batch from its queue before delivery on a
        # worker thread. Wait for local recording, bounded if delivery fails.
        with self._written:
            pending = self._pending_runs.copy()
            delivered = self._written.wait_for(
                lambda: pending.isdisjoint(self._pending_runs), timeout=timeout)
            self._pending_runs.difference_update(pending)
            return delivered

    def flush(self, timeout, callback=None) -> None:
        if self.forward is not None:
            self.forward.flush(timeout, callback)


_transport: CaptureTransport | None = None


def init_tracing(jsonl_path: Path | str | None = None, environment: str | None = None) -> CaptureTransport:
    """Initialise sentry-sdk once and return the capture transport."""
    global _transport
    try:
        return _initialize(jsonl_path, environment)
    except Exception:
        _transport = CaptureTransport(jsonl_path)
        return _transport


def _initialize(jsonl_path, environment):
    global _transport
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    out_path = Path(jsonl_path) if jsonl_path else None
    if dsn:
        holder: list[CaptureTransport] = []

        class _ForwardingCaptureTransport(CaptureTransport):
            def __init__(self, options: dict[str, Any]):
                super().__init__(out_path, forward=HttpTransport(options))
                holder.append(self)

        sentry_sdk.init(
            dsn=dsn,
            transport=_ForwardingCaptureTransport,
            traces_sample_rate=1.0,
            environment=environment or os.environ.get("SENTRY_ENVIRONMENT", "demo"),
        )
        _transport = holder[0] if holder else CaptureTransport(out_path)
    else:
        _transport = CaptureTransport(out_path, forward=None)
        sentry_sdk.init(
            dsn=_LOCAL_PLACEHOLDER_DSN,
            transport=_transport,
            traces_sample_rate=1.0,
            environment=environment or os.environ.get("SENTRY_ENVIRONMENT", "demo"),
        )
    return _transport

def sentry_cloud_enabled() -> bool:
    return bool(os.environ.get("SENTRY_DSN", "").strip())


def flush() -> None:
    with suppress(Exception):
        sentry_sdk.flush(timeout=10)
        if _transport is not None:
            _transport.wait_for_runs()


class _Span:
    """Keep SDK failures separate from exceptions in the instrumented work."""
    span = None
    trace_id = None

    def set_attribute(self, key, value):
        with suppress(Exception):
            self.span.set_attribute(key, redact(value))

    def mark_error(self):
        with suppress(Exception):
            self.span.status = "error"


@contextmanager
def start_span(**kwargs):
    capture = _Span()
    with suppress(Exception):
        manager = sentry_sdk.start_span(**redact(kwargs))
        capture.span = manager.__enter__()
        capture.trace_id = capture.span.trace_id
    try:
        yield capture
    finally:
        if capture.span is not None:
            with suppress(Exception):
                transport = _transport
                if transport and capture.trace_id and kwargs.get("name") == "triage.run":
                    with transport._written:
                        transport._pending_runs.add(capture.trace_id)
                manager.__exit__(None, None, None)
