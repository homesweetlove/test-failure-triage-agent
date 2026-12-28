"""Prepare masked review items or recompute scores from the published ledger."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random
import statistics

HERE = Path(__file__).resolve().parent
MODELS = ("qwen", "q15", "smol")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def prepare(folder):
    from cases import generate
    from compare import analyze_log, mask_secrets
    cases = generate()
    docs = {name: [json.loads(s) for s in (folder / f"{name}.jsonl").read_text().splitlines()]
            for name in MODELS}
    if not all(len(d) == len(cases) == 15 for d in docs.values()):
        raise ValueError("Require exactly 15 predictions per model")
    items = []
    for i, c in enumerate(cases):
        log = mask_secrets(c["log"])
        base = analyze_log(log)
        rules = dict(id=c["id"], target=c["target"], rules=base.category, prediction=base.category,
                     status="rules", sha256=digest(log), selective=base.category == "unknown" or base.confidence == "low",
                     explanation=" ".join(base.root_cause_candidates), next_step=base.recommended_fix)
        for name in ("rules", *MODELS):
            row = rules if name == "rules" else docs[name][i]
            for key in ("id", "target", "rules", "selective", "sha256"):
                if row[key] != rules[key]:
                    raise ValueError(f"{name} {i} mismatched {key}, check environment")
            items.append((name, row))
    random.SystemRandom().shuffle(items)
    with (folder / "blind.jsonl").open("x") as public, (folder / "key.jsonl").open("x") as private:
        for num, (name, row) in enumerate(items, 1):
            item = dict(number=num, case=row["id"], explanation=row["explanation"], check=row["next_step"])
            print(json.dumps(item, ensure_ascii=False), file=public)
            print(json.dumps(dict(number=num, model=name, **row)), file=private)


def ledger(folder):
    marks = (folder / "marks.txt").read_text().split()
    rows = [json.loads(line) for line in (folder / "key.jsonl").read_text().splitlines()]
    if len(marks) != 60 or len(rows) != 60:
        raise ValueError("Expected 60 scores")
    cols = ["number", "model", "id", "target", "prediction", "status", "reason", "selective",
            "cause", "check", "classification_s", "advice_s", "classification_tokens", "advice_tokens", "sha256"]
    # Publish only controlled-fixture suggestions for independent review.
    # Issue-derived text and local dataset input logs stay out of the export.
    sample = [{k: r[k] for k in ("number", "id", "explanation", "next_step")}
              for r in rows if r["id"].startswith("py-")]
    (folder / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=2)+"\n",
                                         encoding="utf-8")
    with (folder / "scores.csv").open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for r, mark in zip(rows, marks):
            if mark not in ("00","01","10","11") or (r["status"] == "fallback" and mark != "00"):
                raise ValueError(f"Invalid mark at {r['number']}")
            writer.writerow(dict(r, cause=mark[0], check=mark[1]))


def report(path):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    groups = {m: {r["id"]:r for r in rows if r["model"] == m} for m in ("rules", *MODELS)}
    if len(rows) != 60 or any(len(group) != 15 for group in groups.values()):
        raise ValueError("Incomplete ledger")
    print("set method n categories causes checks both")
    for split, prefix in [("new","py-"), ("previous","holdout2-"), ("all","")]:
        for model, group in groups.items():
            subset = [r for k,r in group.items() if k.startswith(prefix)]
            for r in subset:
                base = groups["rules"][r["id"]]
                if r["status"] == "fallback" and (r["cause"], r["check"]) != ("0", "0"):
                    raise ValueError("Fallback cannot receive credit")
                if any(r[key] != base[key] for key in ("target","sha256","selective")):
                    raise ValueError("Unpaired inputs")
            print(split, model, len(subset), sum(r["prediction"] == r["target"] for r in subset),
                  sum(int(r["cause"]) for r in subset), sum(int(r["check"]) for r in subset),
                  sum(r["cause"] == r["check"] == "1" for r in subset))
    for model in MODELS:
        sample = list(groups[model].values())
        print(model, "valid advice", sum(r["status"]=="available" for r in sample),
              "median classify/advice seconds", *[statistics.median(float(r[k]) for r in sample)
                                                   for k in ("classification_s","advice_s")])
        for selective in (False, True):
            selected = [r for r in sample if not selective or r["selective"]=="True"]
            print("selective" if selective else "hybrid", "attempts", len(selected),
                  "useful pairs", sum(r["cause"] == r["check"] == "1" for r in selected))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["prepare","ledger","report"])
    cli.add_argument("folder", type=Path, nargs="?", default=HERE)
    args = cli.parse_args()
    if args.action == "report":
        report(args.folder/"scores.csv")
    elif args.action == "prepare":
        prepare(args.folder)
    else:
        ledger(args.folder)
