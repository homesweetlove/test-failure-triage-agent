"""Build the synthetic report from the benchmark's bundled source fixture."""
import argparse
import json
from difflib import unified_diff

from run_benchmark import DIRECTORY, ROOT, mock_fixture

from triage_agent.analysis import analyze_log
from triage_agent.html_report import render_html
from triage_agent.llm import MockLLM


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trusted-local", action="store_true", help="Run pytest on the bundled sample")
    args = parser.parse_args()
    cases = json.loads((DIRECTORY / "cases.json").read_text(encoding="utf-8"))
    log = next(case["log"] for case in cases if case.get("fixture") == "sample_repo")
    final, verification, tokens, _ = mock_fixture(log, args.trusted_local)
    result = analyze_log(log)
    patch = final["patch"]
    path = patch["path"]
    source = (ROOT / "examples/sample_repo" / path).read_text(encoding="utf-8")
    changed = source.replace(patch["old"], patch["new"], 1)
    result.unified_diff = "".join(unified_diff(source.splitlines(True), changed.splitlines(True),
                                                "a/" + path, "b/" + path))
    result.root_cause_candidates = ["The caller passes an integer for b. Indexing it with b[0] raises TypeError."]
    result.recommended_fix = "Add the two integer arguments directly."
    result.uncertainty = "The sample suite covers integer addition and division."
    benchmark = json.loads((DIRECTORY / "results.json").read_text(encoding="utf-8"))
    page = render_html(result, verification, benchmark, synthetic=True, log=log,
                       stats=dict(total_tokens=tokens, token_source=MockLLM.token_source))
    (ROOT / "docs/report-demo.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
