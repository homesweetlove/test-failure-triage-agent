"""Metadata-only public issue panel. Keep issue text in private local files."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmark_real.collect import clean_lines, redact
from triage_agent.redaction import mask_secrets

SIGNATURES = {
    "py": r"^ *(?:FAILED|ERROR) +\S+\.py(?:::|\s)|^=+ short test summary info",
    "go": r"^ *--- FAIL: \S+",
    "rs": r"^ *test \S+ \.\.\. FAILED|test result: FAILED|^ *---- \S+ stdout ----",
    "js": r"^ *FAIL +\S+|^ *Test Suites:.*failed",
    "ts": r"^ *FAIL +\S+|^ *Test Suites:.*failed|^ *Test Files .*failed",
}
DETAILS = {
    "py": r"^(?:E +)?(?:[\w.]+(?:Error|Exception|Exit|Warning)\b|assert |Failed:)|^FAILED .+ - \S+",
    "go": r"^(?:panic:|fatal error:|Error:|Error Trace:|[^\s]+_test\.go:\d+:\s*\S+)",
    "rs": r"^thread .+panicked at",
    "ts": r"^(?:(?:\w+\.)*\w*(Error|Exception):|expect\(|Expected:|Cannot find module|Error\b|Test exceeded|Timed out|SyntaxError|Exceeded timeout)",
}
DETAILS["js"] = DETAILS["ts"]


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract(body, source):
    lines = clean_lines(body)
    hits = [i for i, line in enumerate(lines) if re.search(SIGNATURES[source], line)]
    if not hits:
        return
    # Choose a diagnostic near a test-run marker, not the surrounding issue discussion.
    indices = [i for i, s in enumerate(lines) if re.search(DETAILS[source], s.strip())]
    if not indices:
        return
    i = min(indices, key=lambda j: min(abs(h-j) for h in hits))
    h = min(hits, key=lambda j: abs(i-j))
    if abs(h-i) > 55:
        return
    start, end = max(0, min(h, i)-4), min(len(lines), max(h, i)+9)
    text = "\n".join(lines[start:end]).strip()
    if len(text) > 8000 or len(text.splitlines()) < 3:
        return
    return mask_secrets(redact(text)[0])


def previous():
    return {case["source"]["repo"].lower() for file in ("cases.json", "holdout2/cases.json")
            for case in json.loads((HERE.parent/file).read_text(encoding="utf-8"))}


def build(folder):
    repos = previous()
    seen = set()
    rows = []
    for path in sorted(folder.glob("??-??.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        source = path.stem[-2:]
        for item in data["items"]:
            url = item["url"]
            repo = "/".join(url.split("/")[3:5]).lower()
            if repo in repos or not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/issues/\d+", url):
                continue
            log = extract(item["body"], source)
            if not log:
                continue
            key = digest(re.sub(r"\s+|\d+", "", log))
            if key in seen:
                continue
            repos.add(repo)
            seen.add(key)
            rows.append(dict(url=url, log=log, source=source, query=path.stem, sha256=digest(log)))
    return rows
