#!/usr/bin/env python3
"""Collect holdout2: a NEW independent real-log set, disjoint from ../cases.json.

Independence controls (fixed before any evaluation on this set):
  * Issues created 2019-01-01..2021-12-31 (the original 105 used
    created:>2022-01-01 queries), AND any repo or issue URL present in
    ../cases.json is excluded outright.
  * Permissive licenses only (MIT/Apache-2.0/BSD/ISC/Unlicense/CC0-1.0),
    SPDX id scraped from the public repo page, as in ../collect.py.
  * One case per repo; category round-robin; unknown capped at 1/language.
  * Labels proposed from the primary diagnostic's semantics by
    ../collect.py:propose_category (written independently of
    triage_agent.parsers), then every selected case is manually reviewed;
    overrides/exclusions live in labels.json next to this script.
  * No parser rule was changed or tuned using this set; evaluation is
    run once, after selection, by evaluate.py in this directory.

Usage: python3 collect.py candidates   # network, cached in .cache/
       python3 collect.py build        # labels.json -> .cache/cases.json
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
sys.path.insert(0, str(PARENT))
import collect as base  # noqa: E402  (excerpt/redaction/label proposal reuse)

CACHE = HERE / ".cache"
RANGE = "created:2019-01-01..2021-12-31"
QUERIES = [
    ("python", f'language:python type:issue in:body pytest "FAILED" "AssertionError" {RANGE}'),
    ("python", f'language:python type:issue in:body "ModuleNotFoundError" "Traceback" {RANGE}'),
    ("python", f'language:python type:issue in:body pytest "NoneType" "FAILED" {RANGE}'),
    ("javascript", f'type:issue in:body jest "Cannot find module" "FAIL" {RANGE}'),
    ("javascript", f'language:javascript type:issue in:body jest "Cannot read property" {RANGE}'),
    ("javascript", f'language:javascript type:issue in:body jest "expect" "Test Suites" {RANGE}'),
    ("typescript", f'language:typescript type:issue in:body "error TS" {RANGE}'),
    ("typescript", f'language:typescript type:issue in:body jest "FAIL" "expect" {RANGE}'),
    ("typescript", f'type:issue in:body ts-jest "FAIL" "Test Suites" {RANGE}'),
    ("rust", f'language:rust type:issue in:body "panicked at" assertion {RANGE}'),
    ("rust", f'language:rust type:issue in:body "could not compile" "error" {RANGE}'),
    ("rust", f'language:rust type:issue in:body "panicked at" "index out of bounds" {RANGE}'),
    ("go", f'language:go type:issue in:body "FAIL:" "go test" {RANGE}'),
    ("go", f'language:go type:issue in:body "panic: runtime error" goroutine {RANGE}'),
    ("go", f'language:go type:issue in:body "test timed out" {RANGE}'),
]
TARGETS = {"python": 7, "javascript": 7, "typescript": 7, "rust": 7, "go": 7}
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC",
              "Unlicense", "CC0-1.0", "0BSD", "MIT-0"}
PREFIX = {"python": "py", "javascript": "js", "typescript": "ts",
          "rust": "rs", "go": "go"}


def existing() -> tuple[set[str], set[str]]:
    cases = json.loads((PARENT / "cases.json").read_text())
    return ({c["source"]["url"] for c in cases},
            {c["source"]["repo"].lower() for c in cases})


def stage_candidates() -> None:
    CACHE.mkdir(exist_ok=True)
    log, items = [], []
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
            status, body = base.http_get(url)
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
    ex_urls, ex_repos = existing()
    seen, candidates = set(), []
    rejected = Counter()
    for it in items:
        url = it["html_url"]
        repo = it["repository_url"].split("/repos/", 1)[1]
        if url in seen:
            rejected["duplicate"] += 1
            continue
        seen.add(url)
        if url in ex_urls or repo.lower() in ex_repos:
            rejected["overlap_existing_105"] += 1
            continue
        body = it.get("body") or ""
        if len(body) < 80:
            rejected["no_body"] += 1
            continue
        lang = it["_intended_language"]
        got = base.extract_excerpt(body, lang)
        if not got:
            for alt in base.SIGNATURES:
                if alt != lang and (got := base.extract_excerpt(body, alt)):
                    lang = alt
                    break
        if not got:
            rejected["no_signature"] += 1
            continue
        text, n_sig = got
        if not base.EVIDENCE[lang].search(text):
            rejected["language_mismatch"] += 1
            continue
        if lang == "javascript" and re.search(r"error TS\d+|\.tsx?\b", text):
            lang = "typescript"
        sha = re.search(r"github\.com/[\w.-]+/[\w.-]+/commit/([0-9a-f]{40})", body)
        primary = base.primary_error(text, lang)
        cat, why = base.propose_category(text, primary)
        candidates.append({
            "url": url, "repo": repo, "issue_number": it["number"],
            "title": (it.get("title") or "")[:200],
            "created_at": it.get("created_at"), "language": lang,
            "framework_hint": base.framework_hint(text, lang),
            "log_raw": text, "signature_hits": n_sig,
            "primary_error": primary, "proposed_category": cat,
            "proposed_rationale": why,
            "commit_sha": sha.group(1) if sha else None,
            "query": it["_query"],
        })
    (CACHE / "candidates.json").write_text(json.dumps(candidates, indent=1))
    (CACHE / "collection_attempts.json").write_text(json.dumps(
        {"attempts": log, "rejected": dict(rejected),
         "candidates": len(candidates)}, indent=1))
    print("candidates", len(candidates), Counter(c["language"] for c in candidates))
    print("categories", Counter(c["proposed_category"] for c in candidates))
    print("rejected", dict(rejected))


def quality(c: dict) -> float:
    lines = [ln for ln in c["log_raw"].splitlines() if ln.strip()]
    table = sum(ln.lstrip().startswith("|") for ln in lines) / max(len(lines), 1)
    prose = sum(1 for ln in lines if len(ln) > 110 and ln.count(" ") > 14)
    c["_table_ratio"] = round(table, 2)
    c["_prose_ratio"] = round(prose / max(len(lines), 1), 2)
    score = min(c["signature_hits"], 8)
    score += 2 if re.search(r"Error|panic|assert|Cannot", c["primary_error"]) else 0
    score += 1 if 6 <= len(lines) <= 45 else 0
    return score - 6 * table - 0.5 * prose


def log_like(c: dict) -> bool:
    return (c["_table_ratio"] <= 0.3 and c["_prose_ratio"] <= 0.35
            and c["signature_hits"] >= 2 and bool(re.search(
                r"^(?:E\s+)?[\w.]+(?:Error|Exception|ImproperlyConfigured)\b|^panic:|"
                r"^thread '.*panicked|^assertion|^Cannot |^FAILED |^FAIL\s|^--- FAIL:|"
                r"^error\[E\d+\]|error TS\d+|^Test timeout|undefined: \w",
                c["primary_error"], re.I)))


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
        c["category"] = ov.get("category", c["proposed_category"])
        c["rationale"] = ov.get("rationale", c["proposed_rationale"])
        c["framework_hint"] = ov.get("framework_hint", c["framework_hint"])
        c["label_source"] = ("manual_override" if "category" in ov
                             else "reviewed_proposal")
        c["_quality"] = quality(c)
        kept.append(c)
    # Shortlist per language (category-diverse), then license-filter it.
    shortlist = []
    for lang in TARGETS:
        pool = sorted([c for c in kept if c["language"] == lang and log_like(c)],
                      key=lambda c: (-c["_quality"], c["url"]))
        by_cat: dict[str, list] = defaultdict(list)
        for c in pool:
            by_cat[c["category"]].append(c)
        picked, counts = [], Counter()
        while len(picked) < 30:
            progressed = False
            for cat in sorted(by_cat, key=lambda k: (counts[k], k)):
                if len(picked) >= 30:
                    break
                if by_cat[cat]:
                    picked.append(by_cat[cat].pop(0))
                    counts[cat] += 1
                    progressed = True
            if not progressed:
                break
        shortlist += picked
    repos = sorted({c["repo"] for c in shortlist})
    base.CACHE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=6) as ex:
        licenses = dict(zip(repos, ex.map(base.fetch_license, repos)))
    selected, license_rejected = [], Counter()
    global_used_repos: set[str] = set()  # one case per repo across languages
    for lang, target in TARGETS.items():
        pool = sorted([c for c in shortlist if c["language"] == lang],
                      key=lambda c: (-c["_quality"], c["url"]))
        by_cat = defaultdict(list)
        for c in pool:
            lic, _ = licenses[c["repo"]]
            if lic not in PERMISSIVE:
                license_rejected[lic] += 1
                continue
            by_cat[c["category"]].append(c)
        picked, counts, used_repos = [], Counter(), set(global_used_repos)
        while len(picked) < target:
            progressed = False
            for cat in sorted(by_cat, key=lambda k: (counts[k], k)):
                if len(picked) >= target:
                    break
                if cat == "unknown" and counts[cat] >= 1:
                    continue
                while by_cat[cat] and by_cat[cat][0]["repo"] in used_repos:
                    by_cat[cat].pop(0)
                if not by_cat[cat]:
                    continue
                c = by_cat[cat].pop(0)
                picked.append(c)
                counts[cat] += 1
                used_repos.add(c["repo"])
                progressed = True
            if not progressed:
                break
        selected += picked
        global_used_repos |= {c["repo"] for c in picked}
    cases, counters = [], Counter()
    for c in sorted(selected, key=lambda c: (c["language"], c["url"])):
        log, applied = base.redact(c["log_raw"])
        if base.RESIDUAL.search(log):
            excluded.append({"url": c["url"], "reason": "residual sensitive pattern"})
            continue
        counters[c["language"]] += 1
        lic, lic_src = licenses[c["repo"]]
        # Redact metadata too: primary_error/rationale/title can carry the
        # same home paths or emails as the log excerpt itself.
        primary, _ = base.redact(c["primary_error"])
        rationale, _ = base.redact(c["rationale"])
        title, _ = base.redact(c["title"])
        cases.append({
            "id": f"holdout2-{PREFIX[c['language']]}-{counters[c['language']]:03d}",
            "language": c["language"], "framework_hint": c["framework_hint"],
            "split": "holdout2", "log": log,
            "source": {"type": "github_issue", "url": c["url"],
                       "repo": c["repo"], "issue_number": c["issue_number"],
                       "title": title, "created_at": c["created_at"],
                       "commit_sha": c["commit_sha"],
                       "license": lic, "license_source": lic_src},
            "expected": {"category": c["category"],
                         "rationale": rationale,
                         "primary_error": primary,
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
    attempts.update({"excluded_in_review": excluded, "selected": len(cases),
                     "license_rejected_in_shortlist": dict(license_rejected),
                     "shortlist": len(shortlist)})
    (CACHE / "collection_log.json").write_text(json.dumps(attempts, indent=1))
    print("selected", len(cases), Counter(c["language"] for c in cases))
    print("categories", Counter(c["expected"]["category"] for c in cases))
    print("licenses", Counter(c["source"]["license"] for c in cases))
    for c in cases:
        print(c["id"], c["expected"]["category"], c["source"]["license"],
              c["source"]["url"], "|", c["expected"]["primary_error"][:110])


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "candidates"
    {"candidates": stage_candidates, "build": stage_build}[stage]()
