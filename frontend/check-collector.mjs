import { readFileSync } from "node:fs"
import { test } from "node:test"
import assert from "node:assert/strict"
import { JSDOM } from "jsdom"

function file(name) {
  return readFileSync(new URL("../chrome-extension/"+name, import.meta.url), "utf8")
}

function load() {
  const dom = new JSDOM(file("collector.html"), {runScripts:"outside-only"})
  const w = dom.window
  const clipboard = []
  Object.defineProperty(w.navigator,"clipboard",{value:{writeText:async text => clipboard.push(JSON.parse(text))}})
  Object.assign(w,{AbortSignal,AbortController,TextDecoder})
  w.setTimeout = fn => setTimeout(fn,0)
  w.clearTimeout = clearTimeout
  w.eval(file("collector.js"))
  return {w,clipboard,el:id=>w.document.getElementById(id)}
}

async function finished(el) {
  for(let i=0;i<200 && el("start").hidden;i++) await new Promise(resolve=>setTimeout(resolve,5))
  assert.equal(el("start").hidden,false)
}

test("multisource pagination, duplicate links, cross-board rejection and clipboard selection", async()=>{
  const {w,clipboard,el} = load()
  const calls=[]
  w.document.querySelector("[value=linkedin]").checked=true
  w.fetch=async (url, options)=>{
    assert.equal(options.credentials,"omit")
    calls.push(url.origin)
    if (url.hostname==="himalayas.app") return Response.json({totalCount:1,jobs:[
      {guid:"https://himalayas.app/companies/example/jobs/backend",title:"Test",locationRestrictions:[]}]})
    assert.equal(options.body.get("pageno"),calls.length===2?"1":"2")
    return Response.json({results:[
      {url:"https://www.linkedin.com/jobs/view/123?ref=test",title:"<img onerror=bad()>"},
      {url:"https://wellfound.com/jobs/1234-test",title:"Wrong board"},
      {url:"https://example.org/jobs/view/123",title:"Invalid host"}]})
  }
  el("start").click()
  await finished(el)
  assert.deepEqual(calls,["https://himalayas.app","http://127.0.0.1:8889","http://127.0.0.1:8889"])
  assert.equal(el("total").textContent,"2")
  assert.equal(el("results").querySelector("img"),null)
  el("results").querySelector("input").click()
  el("copy").click()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(clipboard[0].format,"jobagent-collector-v1")
  assert.equal(clipboard[0].jobs.length,1)
  assert.equal(clipboard[0].jobs[0].url,"https://www.linkedin.com/jobs/view/123")
  el("clear").click()
  assert.equal(el("copy").disabled,true)
  w.close()
})

test("capture scrolls only the matching local SearXNG tab, collects direct links and stops at the bottom",async()=>{
  const {w,clipboard,el} = load()
  const url="http://127.0.0.1:8889/search?q=intern"
  const tab=new JSDOM('<div id="results"><article class="result"><h3><a href="https://wellfound.com/jobs/1234-test">Backend</a></h3><p class="content">Test excerpt</p></article></div>',{url,runScripts:"outside-only"})
  let scrolls=0
  tab.window.scrollBy=()=>scrolls++
  w.chrome={tabs:{query:async()=>[{id:7,url},{id:8,url:"http://127.0.0.1:8000/discovery"}]},
    scripting:{executeScript:async ({target,func,args})=>{
      assert.equal(target.tabId,7)
      return [{result:tab.window.eval("("+func.toString()+")")(...args)}]
    }}}
  w.document.querySelector("[value=wellfound]").checked=true
  el("capture").click()
  await finished(el)
  assert.equal(el("errors").textContent,"")
  assert.equal(scrolls,3)
  el("copy").click()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(clipboard[0].jobs.length,1)
  assert.equal(clipboard[0].jobs[0].description,"Test excerpt")
  tab.window.close()
  w.close()
})

test("stop aborts the request and restores the controls",async()=>{
  const {w,el}=load()
  w.fetch=(_,opts)=>new Promise((_,reject)=>opts.signal.addEventListener("abort",()=>reject(new Error("stopped"))))
  el("start").click()
  el("stop").click()
  await finished(el)
  assert.match(el("progress").textContent,/Stopped/)
  assert.equal(el("controls").disabled,false)
  w.close()
})
