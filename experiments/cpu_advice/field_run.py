"""Replay the 20-case CPU comparison from a private field cache."""
import argparse
import csv
import json
from pathlib import Path

from compare import run
from benchmark_real.field.panel import HERE, digest, extract


def selected(cache):
    with (HERE / "cases.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for source in ("py", "go", "rs", "js", "ts"):
        pool = []
        for row in rows:
            if row["source"] != source or int(row["query"][:2]) >= 5:
                continue
            batch = json.loads((cache / (row["query"] + ".json")).read_text(encoding="utf-8"))
            body = next(x["body"] for x in batch["items"] if x["url"] == row["url"])
            log = extract(body, source)
            if not log or digest(log) != row["sha256"]:
                raise ValueError("Changed issue " + row["url"])
            pool.append(dict(id=source + row["rank"], log=log, target=row["reference"]))
        yield from sorted(pool, key=lambda x: len(x["log"]))[:4]


if __name__ == "__main__":
    from llama_cpp import Llama

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("gguf")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = list(selected(args.cache))
    if len(cases) != 20:
        raise ValueError("Incomplete cache")
    model = Llama(model_path=args.gguf, n_ctx=4096, n_threads=4, n_threads_batch=5,
                  n_gpu_layers=0, seed=42, verbose=False)
    with args.output.open("x", encoding="utf-8") as stream:
        run(model, cases, stream)
