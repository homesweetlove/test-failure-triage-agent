"""Portable, inert reports for untrusted diagnostics."""
from __future__ import annotations

import json

from .analysis import AnalysisResult
from .redaction import mask_secrets, redact


def render_json(result: AnalysisResult | None) -> str:
    return json.dumps(redact(result.to_dict()) if result else None, indent=2, ensure_ascii=False)


def render_markdown(result: AnalysisResult | None) -> str:
    if result is None:
        return "# No failures detected\n"
    sections = ["# Test failure analysis"]
    for key, value in result.to_dict().items():
        if isinstance(value, list):
            value = "\n".join(value)
        if isinstance(value, bool):
            value = str(value).lower()
        label = "Unified diff" if key == "unified_diff" else key.replace("_", " ").capitalize()
        body = "\n".join("    " + s for s in str(value or "—").splitlines())
        sections.append(f"## {label}\n\n{body}")
    return mask_secrets("\n\n".join(sections) + "\n")
