"""Score the ledger offline, or re-extract public issues with opt-in network access."""
import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

if __package__:
    from .panel import HERE, digest, extract
else:
    from panel import HERE, digest, extract
from triage_agent.parsers import parse_failure_log


def fetch(query):
    params = urllib.parse.urlencode({"q": query, "per_page": 100})
    request = urllib.request.Request("https://api.github.com/search/issues?" + params,
                                     headers={"User-Agent": "test-triage-research"})
    with urllib.request.urlopen(request, timeout=35) as response:
        data = json.loads(response.read(16_000_000))
    return {item["html_url"]: item.get("body") or "" for item in data["items"]}


def replay(rows, queries, cache):
    matched = drift = missing = changed = correct = 0
    for index, (name, query) in enumerate(queries.items()):
        if cache is None and index:
            time.sleep(7)
        selected = [row for row in rows if row["query"] == name]
        try:
            if cache is None:
                bodies = fetch(query)
            else:
                batch = json.loads((cache / (name + ".json")).read_text(encoding="utf-8"))
                bodies = {x["url"]: x["body"] for x in batch["items"]}
        except (OSError, ValueError, KeyError) as exc:
            print(name, type(exc).__name__)
            missing += len(selected)
            continue
        for row in selected:
            if row["url"] not in bodies:
                missing += 1
                continue
            log = extract(bodies[row["url"]], row["source"])
            if not log or digest(log) != row["sha256"]:
                drift += 1
                continue
            category = parse_failure_log(log)["category"]
            matched += 1
            changed += category != row["candidate"]
            correct += category == row["reference"]
    print(f"matched={matched}/{len(rows)} missing={missing} drift={drift} "
          f"agreement={correct}/{matched} changed_predictions={changed}")
    return int(matched != len(rows) or changed != 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", choices=("cases", "reuse", "fresh"), default="cases")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fetch", action="store_true")
    source.add_argument("--cache", type=Path)
    args = parser.parse_args()
    with (HERE / f"{args.panel}.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for key in ("baseline", "candidate"):
        correct = sum(r[key] == r["reference"] for r in rows)
        wrong = sum(r[key] != r["reference"] and r[key] != "unknown" for r in rows)
        print(f"stored {key}: agreement={correct}/{len(rows)} wrong_specific={wrong}")
    if args.fetch or args.cache:
        return replay(rows, json.loads((HERE / "queries.json").read_text(encoding="utf-8")), args.cache)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
