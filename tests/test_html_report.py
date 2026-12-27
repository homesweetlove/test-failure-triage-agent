from triage_agent.analysis import AnalysisResult, analyze_log
from triage_agent.cli import main
from triage_agent.html_report import render_html


def test_untrusted_log_and_diff():
    attack = '</pre><script>alert("x")</script>'
    log = f"E   AssertionError: {attack}\nFAILED tests/test_a.py::test_a\npassword=hunter2"
    result = analyze_log(log)
    result.unified_diff = "+" + attack
    page = render_html(result, log=log, verification={"reason": attack})
    assert attack not in page and "hunter2" not in page
    assert page.count("&lt;script&gt;") >= 4
    assert page.count("<script>") == 1


def test_verification_needs_independent_evidence():
    result = AnalysisResult(verified=True, unified_diff="+fixed")
    assert "Unverified" in render_html(result)
    evidence = dict(verified=True, passed=True, applied=True, focused={"passed": True})
    assert "Verified fix" in render_html(result, evidence)
    assert "Verified fix" not in render_html(result, dict(evidence, missing_tests=["test_a"]))
    assert "Verified fix" not in render_html(result, dict(evidence, analysis_only=True))
    assert "Verified fix" not in render_html(None, evidence)


def test_standalone_demo():
    page = render_html(None, synthetic=True)
    assert "No failures detected" in page and "Synthetic demo" in page
    assert "http:" not in page and "https:" not in page
    assert "prefers-color-scheme:dark" in page and "Toggle theme" in page


def test_cli_html(tmp_path):
    log = tmp_path / "test.log"
    log.write_text("E   IndexError: out of range\nsrc/list.py:21: IndexError")
    dest = tmp_path / "report.html"
    assert main(["analyze", "--log", str(log), "--format", "html", "--out", str(dest)]) == 0
    page = dest.read_text(encoding="utf-8")
    assert "src/list.py:21" in page and "mock estimate" in page
    assert "Unverified" in page and "Synthetic demo" not in page
