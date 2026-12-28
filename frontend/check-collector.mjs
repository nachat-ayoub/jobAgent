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

test("manual Google search, clipboard markup, board filters and copy",async()=>{
  const {w,clipboard,el}=load()
  let opened
  w.chrome={tabs:{create:async ({url})=>{opened=new URL(url)}}}
  el("lang").value="fr"
  el("role").value="C++ & React"
  w.document.querySelector("[value=indeed]").checked=false
  el("start").click()
  await finished(el)
  assert.equal(opened.origin,"https://www.google.com")
  assert.equal(opened.searchParams.get("q"),"C++ & React Morocco (site:linkedin.com/jobs/view/ OR site:wellfound.com/jobs/)")
  assert.equal(opened.searchParams.get("lr"),"lang_fr")
  assert.equal(opened.searchParams.get("tbs"),"qdr:w")
  const html='<article><a href="/url?q=https%3A%2F%2Fma.linkedin.com%2Fjobs%2Fview%2F123"><h3>Engineer</h3></a><div class="VwiC3b">Internship</div></article>'+
    '<a href="https://wellfound.com/jobs/123-backend">Developer</a>'+
    '<a href="https://www.indeed.com/viewjob?jk=12345678">Disabled</a>'+
    '<a href="https://evil.com/jobs/123"><img src="x">Fake</a>'
  for(let i=0;i<2;i++) el("paste").onpaste({preventDefault(){},clipboardData:{
    getData:kind=>kind==="text/html"?html:"https://www.linkedin.com/jobs/view/123?tracking=1"}})
  assert.equal(el("total").textContent,"2")
  assert.equal(el("results").querySelector("img"),null)
  el("results").querySelectorAll("input")[1].click()
  el("copy").click()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(clipboard[0].format,"jobagent-collector-v1")
  assert.equal(clipboard[0].jobs.length,1)
  assert.equal(clipboard[0].jobs[0].url,"https://www.linkedin.com/jobs/view/123")
  assert.equal(clipboard[0].jobs[0].description,"Internship")
  el("clear").click()
  assert.equal(el("copy").disabled,true)
  w.close()
})

test("authorized scroll stays on the created tab and follows the next results page",async()=>{
  const {w,el}=load()
  let tab,scrolls=0
  function navigate({url}) {
    tab?.window.close()
    const next=new URL(url)
    next.searchParams.set("start","10")
    const id=new URL(url).searchParams.has("start")?2:1
    tab=new JSDOM('<div id="search"><a href="https://wellfound.com/jobs/'+id+'-dev"><h3>Dev</h3></a></div><a id="pnnext" href="'+next.href+'">Next</a>',{url,runScripts:"outside-only"})
    tab.window.scrollBy=()=>scrolls++
    return {id:7}
  }
  w.chrome={permissions:{request:async()=>true},
    tabs:{create:navigate,get:async()=>({url:tab.window.location.href}),update:(id,args)=>navigate(args)},
    scripting:{executeScript:async ({target,func,args})=>{
      assert.equal(target.tabId,7)
      return [{result:tab.window.eval("("+func.toString()+")")(...args)}]
    }}}
  el("auto").click()
  el("start").click()
  await finished(el)
  assert.equal(el("errors").textContent,"")
  assert.equal(scrolls,6)
  assert.equal(el("total").textContent,"2")
  tab.window.close()
  w.close()
})

test("site access denial and cancellation never launch a search",async()=>{
  const {w,el}=load()
  w.chrome={permissions:{request:async()=>false}}
  el("auto").click()
  el("start").click()
  await finished(el)
  assert.match(el("errors").textContent,/declined/)
  w.chrome.permissions.request=async()=>true
  el("start").click()
  el("stop").click()
  await finished(el)
  assert.match(el("progress").textContent,/Stopped/)
  assert.equal(el("controls").disabled,false)
  w.close()
})
