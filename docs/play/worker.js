const base = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/'
let runtime
async function load(sources) {
  importScripts(base + 'pyodide.js')
  const py = await loadPyodide({indexURL:base})
  py.FS.mkdir('/agent')
  py.FS.writeFile('/agent/__init__.py','')
  for (const name of ['parsers','redaction','analysis'])
    py.FS.writeFile('/agent/'+name+'.py',sources[name])
  py.runPython("import sys, json\nsys.path.insert(0, '/')\nfrom agent.analysis import analyze_log")
  return py
}
onmessage = async ({data}) => {
  try {
    runtime ??= load(data.sources)
    const py = await runtime
    postMessage({ready:true})
    py.globals.set('log_input', data.log)
    const result = py.runPython('json.dumps(r.to_dict() if (r := analyze_log(log_input)) else None)')
    py.globals.delete('log_input')
    postMessage({result:JSON.parse(result)})
  } catch { postMessage({error:true}) }
}
