"""Standalone triage report. Only the theme control requires JavaScript."""
from html import escape

from .analysis import AnalysisResult
from .redaction import mask_secrets


_DARK = """color-scheme:dark;--bg:#10151f;--panel:#191f2c;--ink:#edf1ff;--dim:#acbad2;
 --edge:#333d52;--accent:#a3aeff;--add:#77dfb3;--del:#ff9aab"""
_STYLE = """
:root{color-scheme:light;--bg:#f4f6fa;--panel:#fff;--ink:#19263b;--dim:#516078;
 --edge:#dbe1eb;--accent:#4054bf;--add:#08704c;--del:#af3341}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){DARK_PALETTE}}
:root[data-theme=dark]{DARK_PALETTE}
body{margin:auto;max-width:1040px;padding:0 5vw 48px;background:var(--bg);color:var(--ink);
 font:15px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
header,.bar{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
header{padding:20px 0;border-bottom:1px solid var(--edge);font-weight:650}
button,.badge{border:1px solid var(--edge);border-radius:6px;padding:5px 10px;
 background:var(--panel);color:var(--dim);font:600 13px system-ui}
button{margin-left:auto;cursor:pointer}button:hover,.demo,li::marker{color:var(--accent)}
h1{font-size:clamp(24px,4vw,34px);letter-spacing:-.035em;margin:0}
.bar{margin:30px 0 6px}h2{font-size:16px;margin:0 0 12px}
main{margin-top:24px;display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:18px}
section{background:var(--panel);border:1px solid var(--edge);border-radius:10px;padding:20px;margin-bottom:18px}
code,pre{font:13px/1.65 ui-monospace,monospace}pre{background:var(--bg);padding:14px;
 border-radius:6px;white-space:pre-wrap;margin:10px 0 0}
p,small,td,li{color:var(--dim)}p{margin:10px 0 0}.plus{color:var(--add)}.minus{color:var(--del)}
ol{padding-left:24px;margin:0}li{padding:5px 0 10px 8px}li::marker{font:bold 13px monospace}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:right;border-top:1px solid var(--edge);padding:8px 3px}
:first-child:is(td,th){text-align:left}summary{cursor:pointer}
@media(max-width:760px){main{display:block}section{padding:15px}}
""".replace("DARK_PALETTE", _DARK)


def _text(value):
    return escape(mask_secrets(str(value)))


def _diff(diff):
    lines = []
    for line in mask_secrets(diff).splitlines():
        color = {"+": "plus", "-": "minus"}.get(line[:1], "")
        lines.append(f'<span class="{color}">{_text(line)}</span>')
    return "<pre>" + "\n".join(lines) + "</pre>"


def _benchmark(summary):
    rows = []
    for code, metrics in summary["eval"].items():
        if metrics["status"] == "not_run":
            cells = '<td colspan="2">Not run</td>'
        else:
            cells = "".join(f"<td>{metrics[k]:.1%}</td>" if metrics[k] is not None else "<td>—</td>"
                            for k in ("category_accuracy", "file_accuracy"))
        label = summary["conditions"][code]
        rows.append(f'<tr><td title="{_text(label)}">{_text(code)}</td>{cells}</tr>')
    return f"""<section><h2>Synthetic benchmark · eval</h2>
<table><thead><tr><th>Run</th><th>Category</th><th>File</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<small>A baseline · B rules · C rules + mock · D real model · E real model + verification</small></section>"""


def render_html(result: AnalysisResult | None, verification=None, benchmark=None, *,
                stats=None, synthetic=False, log=None, advice=None) -> str:
    """Pass verification from Toolbox.verify_patch separately from model output."""
    v = verification or {}
    stats = stats or {}
    verified = bool(result and v.get("verified") is True and v.get("passed") is True
                    and v.get("applied") is True and not v.get("analysis_only")
                    and not v.get("missing_tests") and v.get("focused", {}).get("passed") is True)
    badge = '<span class="badge plus">Verified fix</span>' if verified else '<span class="badge">Unverified</span>'
    demo = '<span class="badge demo">Synthetic demo</span>' if synthetic else ""
    title = "No failures detected"
    location = body = ""
    steps = ["Log analyzed"]
    if result:
        title = result.category.replace("_", " ").capitalize()
        location = (result.file or "File unknown") + (f":{result.line}" if result.line else "")
        steps.append(f"Confidence · {result.confidence}")
        tests = "\n".join(result.failed_tests) or "No test identified"
        evidence = "\n".join(result.evidence) or "No diagnostic captured"
        causes = "\n".join(result.root_cause_candidates)
        body = f"""<section><h2>Failing tests</h2><pre>{_text(tests)}</pre>
<p>Evidence</p><pre>{_text(evidence)}</pre></section>
<section><h2>Diagnosis</h2>{_text(causes)}<p>{_text(result.uncertainty)}</p></section>
<section><h2>Recommended fix</h2>{_text(result.recommended_fix)}"""
        if result.unified_diff:
            body += _diff(result.unified_diff)
            steps.append("Patch proposed")
        if not verified:
            body += "".join(f"<p>{_text(item)}</p>" for item in result.needs_confirmation)
        body += "</section>"
        if verified:
            steps.extend(["Focused test passed", "Regression suite passed"])
        else:
            steps.append(v.get("reason") or ("Verification incomplete" if v else "Verification not run"))
    else:
        badge = ""
    if result and advice is not None:
        body += "<section><h2>Model advice (unverified)</h2>"
        for key, value in advice.items():
            body += f"<p>{_text(key.replace('_', ' ').capitalize())}</p><pre>{_text(value)}</pre>"
        body += "</section>"
    if log is not None:
        body += f"<section><details><summary>Input log</summary><pre>{_text(log)}</pre></details></section>"
    usage = "No usage recorded"
    if "total_tokens" in stats:
        usage = f"{stats['total_tokens']} total"
    elif "input_tokens" in stats and "output_tokens" in stats:
        usage = f"{stats['input_tokens']} input · {stats['output_tokens']} output"
    source = stats.get("token_source", "").replace("_", " ").replace("chars div 4", "· characters / 4")
    timeline = "".join(f"<li>{_text(step)}</li>" for step in steps)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_text(title)} · Test triage</title><style>{_STYLE}</style></head>
<body><header>Test failure triage {demo}<button type="button">Toggle theme</button></header>
<div class="bar"><h1>{_text(title)}</h1>{badge}</div><code>{_text(location)}</code>
<main><article>{body}</article><aside>
<section><h2>Timeline</h2><ol>{timeline}</ol></section>
<section><h2>Token usage</h2>{_text(usage)}<br><small>{_text(source)}</small></section>
{_benchmark(benchmark) if benchmark else ''}</aside></main>
<script>
const root = document.documentElement;
document.querySelector('button').onclick = () => {{
  root.dataset.theme = getComputedStyle(root).colorScheme === 'dark' ? 'light' : 'dark';
}};
</script></body></html>
"""
