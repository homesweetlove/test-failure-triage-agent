"""Best-effort masking for diagnostics, reports and model inputs."""
import os
import re

KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "LLM_API_KEY")


def mask_secrets(text: str, *extra: str) -> str:
    for key in sorted(filter(None, [*extra, *(os.getenv(k) for k in KEYS)]), key=len, reverse=True):
        text = text.replace(key, "[REDACTED]")
    text = re.sub(r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)",
                  "[REDACTED]", text, flags=re.S)
    text = re.sub(r"(?i)(\bbearer[ \t]+|\b(?-i:Basic)[ \t]+|\bbasic[ \t]+(?=[\w+/]*[+/=\d]))[\w.+/=-]+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(\bauthorization[ \t]*[:=][ \t]*)[^\r\n]+", r"\1[REDACTED]", text)
    text = re.sub(r"""(?i)((?:\bkey|api[_-]?key|_key|token|password|passwd|pwd|_pass|\bpass|secret|authorization)["']?\s*[:=]\s*)(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;&]+)""",
                  r"\1[REDACTED]", text)
    return re.sub(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+|\b(?:sk-|gh[pousr]_|github_pat_|AIza|AKIA)[\w-]+|(?<=://)[^/\s]+@", "[REDACTED]", text)


def redact(value, *extra):
    if isinstance(value, str):
        return mask_secrets(value, *extra)
    if isinstance(value, list):
        return [redact(v, *extra) for v in value]
    if isinstance(value, dict):
        return {
            mask_secrets(k, *extra): "[REDACTED]" if re.search(
                r"(?i)(?:^key|api[_-]?key|_key|password|passwd|pwd|_pass|\bpass|secret|token|authorization)$", k)
            else redact(v, *extra)
            for k, v in value.items()
        }
    return value
