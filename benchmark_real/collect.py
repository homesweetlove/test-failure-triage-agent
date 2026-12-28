#!/usr/bin/env python3
"""Collect REAL open-source test-failure log excerpts from public GitHub issues.

Source: unauthenticated GitHub Search API (search/issues). Issue bodies that
paste real test/CI failure output are excerpted around failure signatures.
Nothing here is synthesized: every case keeps its source issue URL, repo,
license (SPDX id scraped from the public repo page), commit SHA when the
issue body mentions one, and a redaction record.

Usage:
    python3 collect.py candidates   # fetch (cached) + extract -> .cache/candidates.json
    python3 collect.py build        # apply labels.json, select, split -> .cache/cases.json

labels.json (manual review overrides, keyed by issue URL):
    {"<url>": {"exclude": true, "reason": "..."}}
    {"<url>": {"category": "timeout", "rationale": "...", "language": "go"}}

Rate limits (unauthenticated): search API 10 req/min -> we sleep between
queries and cache every response under .cache/ (gitignored, may contain
unredacted issue text). Set GITHUB_TOKEN to raise limits; never required.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"
UA = {"User-Agent": "test-failure-triage-benchmark-collector",
      "Accept": "application/vnd.github+json"}
if os.environ.get("GITHUB_TOKEN"):
    UA["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]

# (intended language, query). Punctuation is largely stripped by GitHub
# search, so queries use distinctive words; the extractor then requires a
# real failure signature in the excerpt before a candidate is kept.
QUERIES = [
    ("python", 'language:python type:issue in:body pytest "FAILED" "AssertionError" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "ModuleNotFoundError" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body "Traceback (most recent call last)" "TypeError" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body "Traceback (most recent call last)" "NoneType" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "IndexError" "FAILED" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "TimeoutError" "FAILED" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body "ImproperlyConfigured" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "flaky" "FAILED" created:>2022-01-01'),
    ("javascript", 'language:javascript type:issue in:body jest "Test Suites:" "failed" created:>2022-01-01'),
    ("javascript", 'type:issue in:body jest "Cannot find module" "FAIL" created:>2022-01-01'),
    ("javascript", 'type:issue in:body vitest "FAIL" "AssertionError" created:>2022-01-01'),
    ("javascript", 'language:javascript type:issue in:body jest "Cannot read properties" created:>2022-01-01'),
    ("typescript", 'language:typescript type:issue in:body "error TS" created:>2022-01-01'),
    ("typescript", 'language:typescript type:issue in:body jest "FAIL" "expect" created:>2022-01-01'),
    ("rust", 'language:rust type:issue in:body "panicked at" assertion created:>2022-01-01'),
    ("rust", 'language:rust type:issue in:body "could not compile" "error" created:>2022-01-01'),
    ("rust", 'language:rust type:issue in:body "test result: FAILED" created:>2022-01-01'),
    ("go", 'language:go type:issue in:body "FAIL:" "go test" created:>2022-01-01'),
    ("go", 'language:go type:issue in:body "panic: runtime error" created:>2022-01-01'),
    ("go", 'language:go type:issue in:body "test timed out" OR "panic" "goroutine" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "MemoryError" "FAILED" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body "ImproperlyConfigured" "Traceback" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body pytest "environment variable" "not set" created:>2022-01-01'),
    ("javascript", 'type:issue in:body jest "JavaScript heap out of memory" created:>2022-01-01'),
    ("javascript", 'type:issue in:body "OOMKilled" test created:>2022-01-01'),
    ("typescript", 'language:typescript type:issue in:body "FAIL" "Test Suites:" created:>2022-01-01'),
    ("typescript", 'type:issue in:body vitest ".test.ts" "FAIL" created:>2022-01-01'),
    ("typescript", 'language:typescript type:issue in:body jest "expect(received)" created:>2022-01-01'),
    ("go", 'language:go type:issue in:body "Error Trace:" "Not equal" created:>2022-01-01'),
    ("rust", 'language:rust type:issue in:body "panicked at" "index out of bounds" created:>2022-01-01'),
    ("python", 'language:python type:issue in:body "requires Python" "ERROR" pytest created:>2022-01-01'),
    ("javascript", 'type:issue in:body jest "Unsupported engine" node created:>2022-01-01'),
    ("rust", 'language:rust type:issue in:body "requires rustc" OR "rustc version" "error" created:>2022-01-01'),
]

SIGNATURES = {
    "python": re.compile(
        r"Traceback \(most recent call last\)|^FAILED \S+\.py|^ERROR collecting|"
        r"^\s*E\s+\w+(?:Error|Exception)\b|short test summary|"
        r"^_+\s+test\w*\s+_+$|^\w+(?:Error|Exception): .+|"
        r"\d+ failed.*\d+ passed|FAILED \(|^(?:FAIL|ERROR): test", re.M),
    "javascript": re.compile(
        r"^FAIL\s+\S+\.[cm]?[jt]sx?\b|^\s*●\s|Test Suites:.*failed|"
        r"Cannot find module|Cannot read propert|expect\(.+\)\.|"
        r"^\s*[×✕✖]\s|AssertionError|error TS\d+", re.M),
    "typescript": re.compile(
        r"error TS\d+|^FAIL\s+\S+\.[cm]?[jt]sx?\b|^\s*●\s|Test Suites:.*failed|"
        r"Cannot find module|Cannot read propert|expect\(.+\)\.|AssertionError", re.M),
    "rust": re.compile(
        r"panicked at|^test \S+ \.\.\. FAILED|test result: FAILED|"
        r"error\[E\d+\]|could not compile|assertion .*failed|"
        r"thread '[^']+' panicked", re.M),
    "go": re.compile(
        r"^--- FAIL: |^panic: |\S+_test\.go:\d+:|^FAIL\s+\S+\s+[\d.]+s|"
        r"test timed out after|panic: runtime error", re.M),
}
# Cross-language evidence used to confirm/reassign the intended language.
EVIDENCE = {
    "python": re.compile(r"\.py[:\"']|pytest|Traceback \(most recent call last\)"),
    "javascript": re.compile(r"\.[cm]?jsx?\b|jest|vitest|node_modules", re.I),
    "typescript": re.compile(r"\.tsx?\b|error TS\d+|ts-jest|typescript", re.I),
    "rust": re.compile(r"\.rs:\d+|cargo|panicked at|rustc", re.I),
    "go": re.compile(r"\.go:\d+|--- FAIL:|goroutine \d+|go test"),
}

PREFIX = {"python": "py", "javascript": "js", "typescript": "ts",
          "rust": "rs", "go": "go"}
TARGETS = {"python": 30, "javascript": 20, "typescript": 15, "rust": 20, "go": 20}
MAX_PER_REPO = 2
MAX_LINES, MAX_CHARS = 45, 4000

# ---------------------------------------------------------------- fetch

def http_get(url: str, headers=None, timeout=30) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers or UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (OSError, TimeoutError) as e:
        return 0, str(e).encode()


def fetch_queries(log: list) -> list[dict]:
    CACHE.mkdir(exist_ok=True)
    items = []
    for i, (lang, q) in enumerate(QUERIES):
        cache_file = CACHE / f"query_{i:02d}.json"
        if cache_file.exists():
            data = json.loads(cache_file.read_text())
            log.append({"query": q, "language": lang, "cached": True,
                        "total_count": data.get("total_count"),
                        "returned": len(data.get("items", []))})
        else:
            url = ("https://api.github.com/search/issues?per_page=100&q="
                   + urllib.parse.quote(q))
            status, body = http_get(url)
            try:
                data = json.loads(body)
            except ValueError:
                data = {"message": body[:200].decode("utf-8", "replace")}
            log.append({"query": q, "language": lang, "http_status": status,
                        "total_count": data.get("total_count"),
                        "returned": len(data.get("items", [])),
                        "message": data.get("message")})
            if status == 200:
                cache_file.write_text(json.dumps(data))
            time.sleep(6.5)  # unauthenticated search limit: 10/min
        for it in data.get("items", []):
            it["_intended_language"] = lang
            it["_query"] = q
            items.append(it)
    return items


def probe_blocked_apis(log: list) -> None:
    """Record collection routes that do NOT work unauthenticated."""
    probes = [
        ("github_actions_run_logs",
         "https://api.github.com/repos/pytest-dev/pytest/actions/runs/1/logs"),
        ("github_code_search",
         "https://api.github.com/search/code?q=FAILED+repo:pytest-dev/pytest"),
    ]
    for name, url in probes:
        cache_file = CACHE / f"probe_{name}.json"
        if cache_file.exists():
            log.append(json.loads(cache_file.read_text()))
            continue
        status, body = http_get(url, timeout=20)
        entry = {"probe": name, "url": url, "http_status": status,
                 "note": "unauthenticated; public CI log download / code search "
                         "require auth, so issue-pasted logs are the source"}
        cache_file.write_text(json.dumps(entry))
        log.append(entry)


# ---------------------------------------------------------------- excerpt

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def clean_lines(body: str) -> list[str]:
    body = ANSI.sub("", body.replace("\r\n", "\n").replace("\r", "\n"))
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    lines = []
    for raw in body.split("\n"):
        line = raw.rstrip()
        line = re.sub(r"^\s*>\s?", "", line)          # blockquote marker
        if re.match(r"^\s*```", line):
            continue
        if re.match(r"^\s*</?(details|summary|br|p|div)[ >]", line):
            continue
        if re.match(r"^\s*!\[[^\]]*\]\(", line):       # images
            continue
        lines.append(line)
    return lines


def extract_excerpt(body: str, lang: str) -> tuple[str, int] | None:
    """Best window around failure-signature lines. Returns (text, sig_hits)."""
    lines = clean_lines(body)
    sig = SIGNATURES[lang]
    hits = [i for i, ln in enumerate(lines) if sig.search(ln)]
    if not hits:
        return None
    # Candidate windows anchored at each hit; score by signature density.
    best = None
    for h in hits:
        lo, hi = max(0, h - 14), min(len(lines), h + 24)
        window = lines[lo:hi]
        n_sig = sum(1 for ln in window if sig.search(ln))
        prose = sum(1 for ln in window
                    if len(ln) > 90 and ln.count(" ") > 12 and not sig.search(ln))
        score = n_sig * 3 - prose + min(len(window), 30) / 30
        if best is None or score > best[0]:
            best = (score, lo, hi, n_sig)
    _, lo, hi, n_sig = best
    window = lines[lo:hi]
    while window and not window[0].strip():
        window.pop(0)
    while window and not window[-1].strip():
        window.pop()
    if len(window) > MAX_LINES:  # keep densest MAX_LINES slice
        dens = [(sum(1 for ln in window[i:i + MAX_LINES] if sig.search(ln)), i)
                for i in range(len(window) - MAX_LINES + 1)]
        start = max(dens)[1]
        window = window[start:start + MAX_LINES]
    text = "\n".join(window).strip()
    if len([ln for ln in window if ln.strip()]) < 3 or len(text) > MAX_CHARS:
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS].rsplit("\n", 1)[0]
        else:
            return None
    if not sig.search(text):
        return None
    return text, n_sig


# ---------------------------------------------------------------- labeling
# Proposed ground truth from the PRIMARY error semantics, written
# independently of triage_agent.parsers rule order. Every proposal is
# reviewed by a human (labels.json overrides) before build.

def primary_error(text: str, lang: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    pats = [  # priority order; last occurrence wins within a priority
        r"^\s*E\s+(\w+(?:Error|Exception|ImproperlyConfigured)\b.*)$",
        r"^(\w+(?:\.\w+)*(?:Error|Exception|ImproperlyConfigured):.*)$",
        r"^(panic:.*)$", r"^(thread '[^']+' panicked.*)$",
        r"^(error\[E\d+\].*)$", r"^(error TS\d+:.*)$",
        r"^(Cannot find module.*)$", r"^(Cannot read propert.*)$",
        r"^(assertion .*failed.*)$", r"^(--- FAIL:.*)$",
        r"^(FAILED .*)$", r"^(FAIL\s+\S+.*)$",
    ]
    for p in pats:
        found = [m.group(1) for ln in lines if (m := re.match(p, ln))]
        if found:
            return found[-1][:300]
    return lines[-1][:300] if lines else ""


def propose_category(text: str, primary: str) -> tuple[str, str]:
    p, t = primary, text
    primary_rules = [
        ("resource_exhaustion", r"MemoryError|out of memory|OOMKilled|no space left|too many open files",
         "primary error is memory/space/file-descriptor exhaustion"),
        ("timeout", r"TimeoutError|\btimed out\b|\btime ?out\b|deadline exceeded|test timeout of",
         "primary error is a timeout"),
        ("null_reference", r"'NoneType' object|Cannot read propert\w+ (?:'[^']*' )?of (?:null|undefined)|nil pointer dereference|NullPointer",
         "dereference/attribute access on null/None/nil"),
        ("index_error", r"IndexError|index out of (?:range|bounds)|slice bounds out of range",
         "index/slice out of range"),
        ("import_error", r"ModuleNotFoundError|ImportError|cannot import|unresolved import|No module named",
         "module import failure"),
        ("dependency_error", r"Cannot find module|no required module provides|missing dependency",
         "dependency/module resolution failure"),
        ("compilation_error", r"SyntaxError|error\[E\d+\]|error TS\d+|could not compile|undefined: \w",
         "compile/build-time diagnostic"),
        ("configuration_error", r"ImproperlyConfigured|ConfigurationError|missing (?:required )?(?:config|env)",
         "missing/invalid configuration"),
        ("environment_mismatch", r"requires Python|unsupported (?:python|node|version)|version mismatch",
         "runtime/version incompatibility"),
        ("type_mismatch", r"TypeError|mismatched types|is not a function|not subscriptable|NoneType",
         "type error in primary diagnostic"),
        ("assertion_failure", r"AssertionError|assertion .*failed|expect\(|assert\b|left == right",
         "assertion/expectation mismatch"),
    ]
    if re.match(r"(?:FAILED .* - )?AssertionError|assertion .*failed", p):
        return "assertion_failure", "assertion mismatch; primary: " + primary[:160]
    if re.search(r"Cannot find module|Cannot find name.*type declarations", p):
        return "dependency_error", "module resolution failure; primary: " + primary[:160]
    for cat, pat, why in primary_rules:
        if re.search(pat, p, re.I):
            return cat, why + f"; primary: {primary[:160]}"
    text_rules = [
        ("flaky_test", r"flaky (?:test|on|in CI)|is flaky|flakiness|passed on (?:retry|rerun|one rerun)|intermittent failure|fails? intermittently",
         "excerpt itself calls the failure flaky/intermittent or passing on retry"),
        ("timeout", r"test timed out after|deadline exceeded",
         "excerpt reports a test timeout"),
        ("resource_exhaustion", r"OOMKilled|out of memory|no space left on device",
         "excerpt reports resource exhaustion"),
        ("import_error", r"ERROR collecting|ModuleNotFoundError|ImportError",
         "collection/import failure in excerpt"),
        ("compilation_error", r"could not compile|error\[E\d+\]|error TS\d+|build failed",
         "compile/build failure in excerpt"),
        ("configuration_error", r"ImproperlyConfigured|Set the \w+ environment variable",
         "missing configuration in excerpt"),
        ("environment_mismatch", r"requires Python >=|unsupported (?:python|node|version)|version mismatch",
         "version incompatibility in excerpt"),
        ("assertion_failure", r"AssertionError|assertion .*failed|expect\(received\)",
         "assertion failure in excerpt"),
    ]
    for cat, pat, why in text_rules:
        if re.search(pat, t, re.I):
            return cat, why + f"; primary: {primary[:160]}"
    return "unknown", f"no category fits primary diagnostic; primary: {primary[:160]}"


def framework_hint(text: str, lang: str) -> str:
    if lang == "python":
        if re.search(r"^(?:FAIL|ERROR): test|FAILED \(", text, re.M):
            return "unittest"
        return "pytest"
    if lang in ("javascript", "typescript"):
        if re.search(r"vitest", text, re.I):
            return "vitest"
        if re.search(r"error TS\d+", text) and not re.search(r"FAIL|●|Test Suites", text):
            return "tsc"
        return "jest"
    return {"rust": "cargo", "go": "go"}[lang]


# ---------------------------------------------------------------- redaction

REDACTIONS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"), "<email>"),
    ("home_path", re.compile(r"/(?:home|Users)/[^/\s'\"]+"), "/home/<user>"),
    ("windows_user_path", re.compile(r"(?i)[A-Z]:\\+Users\\+[^\\\s'\"]+"), r"C:\\Users\\<user>"),
    ("url_credentials", re.compile(r"(?<=://)[^/\s@]+@"), "<redacted>@"),
    ("token", re.compile(r"\b(?:gh[pousr]_|github_pat_|sk-|AKIA)[\w-]+"), "<redacted>"),
    ("bearer", re.compile(r"(?i)\b(bearer|basic)\s+[\w.+/=-]+"), r"\1 <redacted>"),
    ("secret_assignment", re.compile(
        r"(?i)((?:api[_-]?key|token|password|passwd|secret|authorization)[\"']?\s*[:=]\s*)"
        r"(?:\"[^\"]*\"|'[^']*'|[^\s,;&]+)"), r"\1<redacted>"),
]
RESIDUAL = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}|/(?:home|Users)/(?!<user>)[^/\s'\"]+|"
    r"\b(?:gh[pousr]_|github_pat_|sk-|AKIA)[\w-]+")


def redact(text: str) -> tuple[str, list[str]]:
    applied = []
    for name, pat, repl in REDACTIONS:
        text, n = pat.subn(repl, text)
        if n:
            applied.append(f"{name} x{n}")
    return text, applied


# ---------------------------------------------------------------- licenses

_LICENSE_LOCK = __import__("threading").Lock()


def fetch_license(repo: str) -> tuple[str, str]:
    """SPDX id from the public repo page (no API quota). Cached."""
    cache_file = CACHE / "licenses.json"
    with _LICENSE_LOCK:
        try:
            cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
        except ValueError:
            cache = {}
    if repo in cache:
        return cache[repo]["license"], cache[repo]["source"]
    status, body = http_get(f"https://github.com/{repo}",
                            headers={"User-Agent": UA["User-Agent"]}, timeout=25)
    m = re.search(rb'"spdxId":"([^"]+)"', body)
    lic = m.group(1).decode() if m and status == 200 else "unknown"
    src = "github.com repo page spdxId" if lic != "unknown" else \
        f"not determined (repo page HTTP {status}, no spdxId)"
    with _LICENSE_LOCK:
        try:
            cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
        except ValueError:
            cache = {}
        cache[repo] = {"license": lic, "source": src}
        cache_file.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return lic, src


# ---------------------------------------------------------------- stages

def stage_candidates() -> None:
    log: list = []
    probe_blocked_apis(log)
    items = fetch_queries(log)
    seen, candidates, rejected = set(), [], {"duplicate": 0, "no_signature": 0,
                                             "language_mismatch": 0, "no_body": 0}
    for it in items:
        url = it["html_url"]
        if url in seen:
            rejected["duplicate"] += 1
            continue
        seen.add(url)
        body = it.get("body") or ""
        if len(body) < 80:
            rejected["no_body"] += 1
            continue
        lang = it["_intended_language"]
        got = extract_excerpt(body, lang)
        if not got:  # maybe the log is another language than the query meant
            for alt in SIGNATURES:
                if alt != lang and (got := extract_excerpt(body, alt)):
                    lang = alt
                    break
        if not got:
            rejected["no_signature"] += 1
            continue
        text, n_sig = got
        if not EVIDENCE[lang].search(text):
            rejected["language_mismatch"] += 1
            continue
        repo = it["repository_url"].split("/repos/", 1)[1]
        sha = re.search(r"github\.com/[\w.-]+/[\w.-]+/commit/([0-9a-f]{40})", body)
        primary = primary_error(text, lang)
        cat, why = propose_category(text, primary)
        candidates.append({
            "url": url, "repo": repo, "issue_number": it["number"],
            "title": (it.get("title") or "")[:200],
            "created_at": it.get("created_at"), "language": lang,
            "framework_hint": framework_hint(text, lang),
            "log_raw": text, "signature_hits": n_sig,
            "primary_error": primary, "proposed_category": cat,
            "proposed_rationale": why,
            "commit_sha": sha.group(1) if sha else None,
            "query": it["_query"],
        })
    (CACHE / "candidates.json").write_text(json.dumps(candidates, indent=1))
    (CACHE / "collection_attempts.json").write_text(json.dumps(
        {"attempts": log, "rejected": rejected,
         "candidates": len(candidates)}, indent=1))
    from collections import Counter
    print("candidates", len(candidates), Counter(c["language"] for c in candidates))
    print("categories", Counter(c["proposed_category"] for c in candidates))
    print("rejected", rejected)


def stage_build() -> None:
    candidates = json.loads((CACHE / "candidates.json").read_text())
    labels_file = HERE / "labels.json"
    labels = json.loads(labels_file.read_text()) if labels_file.exists() else {}
    kept, excluded = [], []
    for c in candidates:
        ov = labels.get(c["url"], {})
        if ov.get("exclude"):
            excluded.append({"url": c["url"], "reason": ov.get("reason", "")})
            continue
        c = dict(c)
        c["language"] = ov.get("language", c["language"])
        if "language" not in ov and re.search(r"error TS\d+", c["log_raw"]):
            c["language"] = "typescript"
        c["category"] = ov.get("category", c["proposed_category"])
        c["rationale"] = ov.get("rationale", c["proposed_rationale"])
        c["framework_hint"] = ov.get("framework_hint", c["framework_hint"])
        c["label_source"] = "manual_override" if "category" in ov else "reviewed_proposal"
        kept.append(c)
    # Selection: log-like quality, category round-robin (diversity),
    # per-repo cap, unknown capped at 25% of the language target.
    def quality(c):
        lines = [ln for ln in c["log_raw"].splitlines() if ln.strip()]
        table = sum(ln.lstrip().startswith("|") for ln in lines) / max(len(lines), 1)
        prose = sum(1 for ln in lines if len(ln) > 110 and ln.count(" ") > 14)
        failed_lines = sum(1 for ln in lines
                           if re.match(r"^(FAILED|--- FAIL:|FAIL\s|test \S+ \.\.\. FAILED)", ln))
        score = min(c["signature_hits"], 8)
        score += 2 if re.search(r"Error|panic|assert|Cannot", c["primary_error"]) else 0
        score += 1 if 6 <= len(lines) <= 45 else 0
        score -= 6 * table + 0.5 * prose + max(0, failed_lines - 3)
        c["_table_ratio"] = round(table, 2)
        return score
    for c in kept:
        c["_quality"] = quality(c)
    selected, per_repo = [], {}
    from collections import defaultdict
    for lang, target in TARGETS.items():
        def log_like(c):
            lines = [ln for ln in c["log_raw"].splitlines() if ln.strip()]
            prose = sum(1 for ln in lines if len(ln) > 110 and ln.count(" ") > 14)
            primary_ok = re.search(
                r"^(?:E\s+)?[\w.]+(?:Error|Exception|ImproperlyConfigured)\b|^panic:|^thread '.*panicked|"
                r"^assertion|^Cannot |^FAILED |^FAIL\s|^--- FAIL:|^error\[E\d+\]|"
                r"error TS\d+|^Test timeout|undefined: \w|linker .*not found",
                c["primary_error"], re.I)
            return (c["_table_ratio"] <= 0.3 and prose / max(len(lines), 1) <= 0.35
                    and bool(primary_ok) and c["signature_hits"] >= 2)
        pool = sorted([c for c in kept if c["language"] == lang and log_like(c)],
                      key=lambda c: (-c["_quality"], c["url"]))
        seen_primary, deduped = set(), []
        for c in pool:
            key = (c["repo"], c["primary_error"][:80])
            if key in seen_primary:
                continue
            seen_primary.add(key)
            deduped.append(c)
        pool = deduped
        by_cat = defaultdict(list)
        for c in pool:
            by_cat[c["category"]].append(c)
        unknown_cap = max(2, target // 4)
        picked, picked_cat = [], defaultdict(int)
        while len(picked) < target:
            progressed = False
            for cat in sorted(by_cat, key=lambda k: (picked_cat[k], k)):
                if len(picked) >= target:
                    break
                if cat == "unknown" and picked_cat[cat] >= unknown_cap:
                    continue
                while by_cat[cat] and per_repo.get(by_cat[cat][0]["repo"], 0) >= MAX_PER_REPO:
                    by_cat[cat].pop(0)
                if not by_cat[cat]:
                    continue
                c = by_cat[cat].pop(0)
                picked.append(c)
                picked_cat[cat] += 1
                per_repo[c["repo"]] = per_repo.get(c["repo"], 0) + 1
                progressed = True
            if not progressed:  # relax unknown cap only if starving
                if by_cat.get("unknown"):
                    unknown_cap += 2
                    continue
                break
        selected += picked
    # Licenses (parallel, cached).
    repos = sorted({c["repo"] for c in selected})
    with ThreadPoolExecutor(max_workers=6) as ex:
        licenses = dict(zip(repos, ex.map(fetch_license, repos)))
    # Split by repo group (no repo in both splits), stratified by language.
    cases = []
    counters: dict[str, int] = {}
    by_lang: dict[str, list] = {}
    for c in selected:
        by_lang.setdefault(c["language"], []).append(c)
    for lang in sorted(by_lang):
        group = sorted(by_lang[lang],
                       key=lambda c: hashlib.sha256(c["repo"].encode()).hexdigest())
        repo_split, flip = {}, False
        for c in group:
            if c["repo"] not in repo_split:
                repo_split[c["repo"]] = "eval" if flip else "dev"
                flip = not flip
            c["split"] = repo_split[c["repo"]]
        group.sort(key=lambda c: c["url"])
        for c in group:
            counters[lang] = counters.get(lang, 0) + 1
            log, applied = redact(c["log_raw"])
            residual = RESIDUAL.search(log)
            if residual:
                excluded.append({"url": c["url"],
                                 "reason": "residual sensitive pattern"})
                continue
            lic, lic_src = licenses[c["repo"]]
            cases.append({
                "id": f"real-{PREFIX[lang]}-{counters[lang]:03d}",
                "language": lang, "framework_hint": c["framework_hint"],
                "split": c["split"], "log": log,
                "source": {"type": "github_issue", "url": c["url"],
                           "repo": c["repo"], "issue_number": c["issue_number"],
                           "title": redact(c["title"])[0], "created_at": c["created_at"],
                           "commit_sha": c["commit_sha"],
                           "license": lic, "license_source": lic_src},
                "expected": {"category": c["category"],
                             "rationale": redact(c["rationale"])[0],
                             "primary_error": redact(c["primary_error"])[0],
                             "label_source": c["label_source"]},
                "redaction": {"checked": True, "applied": applied,
                              "residual_scan": "clean"},
                "extraction": {"query": c["query"],
                               "signature_hits": c["signature_hits"],
                               "excerpt_lines": len(log.splitlines())},
            })
    cases.sort(key=lambda c: c["id"])
    (CACHE / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    attempts = json.loads((CACHE / "collection_attempts.json").read_text())
    attempts["excluded_in_review"] = excluded
    attempts["selected"] = len(cases)
    (CACHE / "collection_log.json").write_text(json.dumps(attempts, indent=1))
    from collections import Counter
    print("selected", len(cases), Counter(c["language"] for c in cases))
    print("split", Counter(c["split"] for c in cases))
    print("categories", Counter(c["expected"]["category"] for c in cases))
    print("licenses", Counter(c["source"]["license"] for c in cases))
    print("with sha", sum(1 for c in cases if c["source"]["commit_sha"]))
    print("excluded", len(excluded))


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "candidates"
    {"candidates": stage_candidates, "build": stage_build}[stage]()
