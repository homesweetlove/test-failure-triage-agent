"""Build demo/trace_viewer.html from the ACTUAL captured span dumps in artifacts/.

The page embeds artifacts/spans_{buggy,fixed}.jsonl, result_*.json and
benchmark.json verbatim. It is a local visualisation of spans captured from
sentry-sdk's transport; it is not a Sentry UI screenshot.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "artifacts"


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def main() -> None:
    data = {}
    for sc in ("buggy", "fixed"):
        res = json.loads((ART / f"result_{sc}.json").read_text())
        spans = [s for s in load_jsonl(ART / f"spans_{sc}.jsonl") if s["trace_id"] == res["trace_id"]]
        data[sc] = {"result": res, "spans": spans}
    bench_path = ART / "benchmark.json"
    data["benchmark"] = json.loads(bench_path.read_text()) if bench_path.exists() else None
    payload = json.dumps(data).replace("</", "<\\/")
    html = TEMPLATE.replace("/*__DATA__*/", payload)
    out = ROOT / "demo" / "trace_viewer.html"
    out.write_text(html)
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TestFailureTriageAgent — local trace viewer (buggy vs fixed)</title>
<style>
 body{font-family:ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#0f1117;color:#e6e6e6}
 header{padding:18px 24px;border-bottom:1px solid #2a2e3a}
 h1{font-size:20px;margin:0 0 6px} .sub{color:#9aa3b2;font-size:13px}
 .note{margin:12px 24px;padding:10px 14px;border:1px solid #6b4f1d;background:#2a2213;border-radius:8px;font-size:13px}
 .tabs{display:flex;gap:8px;padding:0 24px;margin-top:12px}
 .tabs button{background:#1a1e29;color:#e6e6e6;border:1px solid #2a2e3a;border-radius:6px;padding:6px 14px;cursor:pointer}
 .tabs button.active{background:#6c5ce7;border-color:#6c5ce7}
 main{padding:16px 24px 40px}
 table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0 18px}
 th,td{border-bottom:1px solid #232734;padding:6px 8px;text-align:left;vertical-align:top}
 th{color:#9aa3b2;font-weight:600}
 .cols{display:grid;grid-template-columns:1fr 1fr;gap:18px}
 @media(max-width:900px){.cols{grid-template-columns:1fr}}
 .card{background:#151925;border:1px solid #232734;border-radius:10px;padding:12px 14px}
 .card h2{font-size:15px;margin:0 0 8px}
 .row{display:grid;grid-template-columns:minmax(260px,38%) 1fr 70px;gap:8px;align-items:center;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;padding:2px 0;cursor:pointer;border-radius:4px}
 .row:hover{background:#1c2130}
 .barwrap{position:relative;height:12px;background:#1c2130;border-radius:3px}
 .bar{position:absolute;top:0;height:12px;border-radius:3px;min-width:2px}
 .op-agent{background:#6c5ce7}.op-chat{background:#00b894}.op-tool{background:#0984e3}.op-toolerr{background:#d63031}
 .op-verify{background:#fdcb6e}.op-other{background:#636e72}.op-sub{background:#3d4455}
 .err{color:#ff7675}
 .legend span{display:inline-block;margin-right:12px;font-size:12px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle}
 pre{background:#0b0d13;border:1px solid #232734;border-radius:8px;padding:10px;overflow:auto;font-size:12px;max-height:380px}
 .ok{color:#55efc4}.bad{color:#ff7675}
 .pill{font-size:11px;padding:1px 6px;border-radius:10px;border:1px solid #3a3f4f;margin-left:6px}
</style></head><body>
<header>
 <h1>TestFailureTriageAgent — local trace viewer</h1>
 <div class="sub">Span data captured from the real <code>sentry-sdk</code> transport output during local runs. Click a span row to inspect its attributes.</div>
</header>
<div class="note" id="note"></div>
<div class="tabs">
 <button data-view="compare" class="active">Compare</button>
 <button data-view="buggy">Buggy trace</button>
 <button data-view="fixed">Fixed trace</button>
</div>
<main id="main"></main>
<script>
const DATA = /*__DATA__*/;
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function cls(s){
  if(s.op==='gen_ai.invoke_agent') return 'op-agent';
  if(s.op==='gen_ai.chat') return 'op-chat';
  if(s.op==='gen_ai.execute_tool') return s.status!=='ok' ? 'op-toolerr' : 'op-tool';
  if(s.op==='triage.verify') return 'op-verify';
  if((s.op||'').startsWith('subprocess')) return 'op-sub';
  return 'op-other';
}

function ordered(spans){
  const byParent = {};
  spans.forEach(s => { (byParent[s.parent_span_id||'root'] ||= []).push(s); });
  Object.values(byParent).forEach(l => l.sort((a,b)=>a.start_timestamp-b.start_timestamp));
  const ids = new Set(spans.map(s=>s.span_id));
  const roots = spans.filter(s => !s.parent_span_id || !ids.has(s.parent_span_id)).sort((a,b)=>a.start_timestamp-b.start_timestamp);
  const out = [];
  (function walk(s, d){ out.push([s,d]); (byParent[s.span_id]||[]).forEach(c=>walk(c,d+1)); }) ;
  roots.forEach(r => (function walk(s,d){ out.push([s,d]); (byParent[s.span_id]||[]).forEach(c=>walk(c,d+1)); })(r,0));
  return out;
}

function waterfall(sc){
  const spans = DATA[sc].spans;
  const t0 = Math.min(...spans.map(s=>s.start_timestamp));
  const t1 = Math.max(...spans.map(s=>s.end_timestamp));
  const total = Math.max(t1 - t0, 1e-6);
  let h = `<div class="legend"><span><i class="op-agent"></i>invoke_agent</span><span><i class="op-chat"></i>chat</span><span><i class="op-tool"></i>execute_tool</span><span><i class="op-toolerr"></i>tool error</span><span><i class="op-verify"></i>verify</span><span><i class="op-sub"></i>subprocess (pytest)</span></div>`;
  ordered(spans).forEach(([s,d], i) => {
    const left = (s.start_timestamp - t0)/total*100, w = (s.end_timestamp - s.start_timestamp)/total*100;
    const label = `${'&nbsp;&nbsp;'.repeat(d)}${esc(s.name)}${s.status!=='ok' ? ' <span class="err">['+esc(s.attributes['error.type']||s.status)+']</span>' : ''}${s.attributes['triage.retry_of_failed_call'] ? ' <span class="pill">retry</span>' : ''}`;
    h += `<div class="row" data-sc="${sc}" data-id="${s.span_id}"><div>${label}</div><div class="barwrap"><div class="bar ${cls(s)}" style="left:${left}%;width:${w}%"></div></div><div>${s.duration_ms} ms</div></div>`;
  });
  return h;
}

function summaryTable(){
  const b = DATA.benchmark;
  const rows = [
    ['Verified fix (pytest passes after patch)', r=>r.verification.passed],
    ['Model calls (gen_ai.chat spans)', r=>r.span_summary.chat_spans],
    ['Tool calls (gen_ai.execute_tool spans)', r=>r.span_summary.tool_spans],
    ['Tool error spans', r=>r.span_summary.tool_error_spans],
    ['Retries of the same failed tool call', r=>r.stats.retries],
    ['Input tokens (' + DATA.buggy.result.stats.token_source + ')', r=>r.stats.input_tokens],
    ['Output tokens (' + DATA.buggy.result.stats.token_source + ')', r=>r.stats.output_tokens],
    ['Total spans incl. subprocess', r=>r.span_summary.spans_total],
    ['Wall-clock ms (single run)', r=>r.wall_ms],
  ];
  let h = '<table><tr><th>Metric (single captured run)</th><th>buggy</th><th>fixed</th></tr>';
  rows.forEach(([n,f]) => { const vb=f(DATA.buggy.result), vf=f(DATA.fixed.result);
    const fmt = v => v===true?'<span class="ok">true</span>':v===false?'<span class="bad">false</span>':esc(v);
    h += `<tr><td>${esc(n)}</td><td>${fmt(vb)}</td><td>${fmt(vf)}</td></tr>`; });
  h += '</table>';
  if(b){
    h += `<h3>Median over ${b.runs_per_scenario} runs (llm=${esc(b.llm_backend)})</h3><table><tr><th>Metric</th><th>buggy</th><th>fixed</th></tr>`;
    ['wall_ms','agent_excluding_verify_ms','verify_ms','gen_ai_spans','chat_spans','tool_spans','tool_error_spans','retries','input_tokens','output_tokens'].forEach(k=>{
      h += `<tr><td>${k}</td><td>${esc(b.scenarios.buggy.median[k])}</td><td>${esc(b.scenarios.fixed.median[k])}</td></tr>`; });
    h += '</table>';
  }
  return h;
}

function diag(sc){
  const r = DATA[sc].result;
  return `<div class="card"><h2>${sc}: diagnosis</h2><pre>${esc(JSON.stringify({diagnosis:r.diagnosis, verification:r.verification}, null, 2))}</pre></div>`;
}

function render(view){
  const m = document.getElementById('main');
  if(view==='compare'){
    m.innerHTML = summaryTable() + `<div class="cols"><div class="card"><h2>buggy — path normalisation defect</h2>${waterfall('buggy')}</div><div class="card"><h2>fixed — paths mapped into repo</h2>${waterfall('fixed')}</div></div><div style="height:14px"></div><div class="cols">${diag('buggy')}${diag('fixed')}</div><div class="card" style="margin-top:14px"><h2>Span attributes</h2><pre id="detail">Click a span above.</pre></div>`;
  } else {
    m.innerHTML = `<div class="card"><h2>${view}</h2>${waterfall(view)}</div><div style="height:14px"></div>${diag(view)}<div class="card" style="margin-top:14px"><h2>Span attributes</h2><pre id="detail">Click a span above.</pre></div>`;
  }
  document.querySelectorAll('.row').forEach(el => el.onclick = () => {
    const s = DATA[el.dataset.sc].spans.find(x=>x.span_id===el.dataset.id);
    document.getElementById('detail').textContent = JSON.stringify(s, null, 2);
  });
}

(function(){
  const dest = DATA.buggy.result.sentry_destination;
  document.getElementById('note').innerHTML = `<b>Data source:</b> ${esc(dest)} — local JSONL capture from the 7-run CLI benchmark (same sentry-sdk 3.1.0 schema verified live in Sentry Cloud <code>demo-clean</code>: buggy trace <code>179e5677c7fe43f6a188af9c1c8d3767</code>, fixed trace <code>a84fba3b1a724e0bb5a70b57e84cf33a</code>). ` +
    `Model backend: <b>${esc(DATA.buggy.result.llm_backend)}</b> (${esc(DATA.buggy.result.model)}). Token counts from the mock backend are estimates (characters/4), not real tokenizer or provider usage. ` +
    `Wall-clock time is dominated by pytest subprocesses: the fixed run executes pytest twice (agent check + independent verification), so it is slower end-to-end even though it makes fewer model/tool calls.`;
})();

document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('.tabs button').forEach(x=>x.classList.remove('active'));
  b.classList.add('active'); render(b.dataset.view);
});
render('compare');
</script></body></html>
"""


if __name__ == "__main__":
    main()
