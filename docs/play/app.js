const el = id => document.getElementById(id)
const log = el('log'), run = el('run'), result = el('result')
let bundle, worker, timer, report
const bytes = () => new TextEncoder().encode(log.value).length
function add(tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  result.append(node)
}
function reset(message) {
  clearTimeout(timer)
  report = null
  el('save').disabled = true
  run.disabled = !bundle || !log.value.trim() || bytes()>65536
  result.replaceChildren()
  el('size').textContent = bytes().toLocaleString()+' bytes'
  if (message) add('h2',message)
}
function render(data) {
  reset()
  if (!data) return add('h2','No failure detected')
  report = data
  el('save').disabled = false
  add('h2',data.category.replaceAll('_',' ').replace(/^./,x=>x.toUpperCase()))
  add('p',data.failed_tests.join(', ') || 'Test name unavailable')
  if (data.file) {
    add('h3','Location')
    add('code',data.file+(data.line ? ':'+data.line : ''))
  }
  if (data.evidence.length) {
    add('h3','Evidence')
    add('pre',data.evidence.join('\n'))
  }
  add('h3','Next check')
  add('p',data.recommended_fix)
  add('small','Confidence: '+data.confidence+' · No patch verified')
}
function stop() {
  worker?.terminate()
  worker = null
}
function edit() {
  stop()
  for (const b of el('samples').children) b.setAttribute('aria-pressed','false')
  reset(bytes()>65536?'Log exceeds 64 KiB':log.value.trim()?'Ready to analyze':'Waiting for a log')
}
log.oninput = edit
el('clear').onclick = () => { log.value=''; edit(); log.focus() }
el('save').onclick = () => {
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}))
  a.download='triage.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
run.onclick = () => {
  const sample = Object.values(bundle.examples).find(x=>x.log===log.value)
  if (sample) return render(sample.report)
  const fail=()=>{stop();reset('Analysis stopped. Check your connection and retry.')}
  reset('Loading Python…')
  run.disabled=true
  try {
    worker ??= new Worker('worker.js')
    worker.onerror=fail
    worker.onmessage=({data})=>{
      if (data.error) return fail()
      if (data.ready) {
        clearTimeout(timer)
        result.replaceChildren()
        add('h2','Analyzing…')
        timer=setTimeout(fail,5000)
      } else render(data.result)
    }
    timer=setTimeout(fail,60000)
    worker.postMessage({sources:bundle.sources,log:log.value})
  } catch { fail() }
}
fetch('bundle.json').then(r=>r.json()).then(data=>{
  bundle=data
  for (const [name,example] of Object.entries(data.examples)) {
    const button=document.createElement('button')
    button.textContent=name
    button.onclick=()=>{
      log.value=example.log
      edit()
      button.setAttribute('aria-pressed','true')
      render(example.report)
    }
    el('samples').append(button)
  }
  el('samples').firstChild.click()
}).catch(()=>reset('Could not load examples. Refresh to retry.'))
