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
  assert.equal(opened.searchParams.get("q"),"C++ & React Morocco site:linkedin.com/jobs/view/")
  assert.equal(opened.searchParams.get("lr"),"lang_fr")
  assert.equal(opened.searchParams.get("tbs"),"qdr:w")
  const html='<article><a href="/url?q=https%3A%2F%2Fma.linkedin.com%2Fjobs%2Fview%2F123"><h3>Engineer</h3></a><div class="VwiC3b">Internship</div></article>'+
    '<a href="https://wellfound.com/jobs/123-backend">Developer</a>'+
    '<a href="https://www.indeed.com/viewjob?jk=12345678">Disabled</a>'+
    '<a href="https://evil.com/jobs/123"><img src="x">Fake</a>'
  for(let i=0;i<2;i++) el("paste").onpaste({preventDefault(){},clipboardData:{
    getData:kind=>kind==="text/html"?html:"https://www.linkedin.com/jobs/view/123?tracking=1"}})
  assert.equal(el("total").textContent,"1")
  el("next").click()
  await new Promise(resolve=>setImmediate(resolve))
  assert.equal(opened.searchParams.get("q"),"C++ & React Morocco site:wellfound.com/jobs/")
  assert.equal(el("next").hidden,true)
  el("paste").onpaste({preventDefault(){},clipboardData:{getData:kind=>kind==="text/html"?html:""}})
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

function simulate({w,el}, onStep, render) {
  let tab
  const visits=[], steps=[]
  function navigate({url}) {
    tab?.window.close()
    const next=new URL(url)
    const board=next.searchParams.get("q").split("site:")[1]
    const page=next.searchParams.has("start")?2:1
    visits.push([board,page])
    next.searchParams.set("start","10")
    const links=[
      "https://www.linkedin.com/jobs/view/"+page,
      "https://www.indeed.com/viewjob?jk=1234567"+page,
      "https://wellfound.com/jobs/"+page+"-dev"]
    const html=links.map(link=>'<a href="'+link+'"><h3>Dev</h3></a>').join("")
    tab=new JSDOM(render ? render(new URL(url)) : '<div id="search">'+html+'</div><a id="pnnext" href="'+next.href+'">Next</a>',{url,runScripts:"outside-only"})
    const view=tab.window
    Object.defineProperty(view.document.documentElement,"scrollHeight",{value:2*view.innerHeight})
    view.scrollBy=({top,behavior})=>{
      steps.push([top,behavior])
      view.scrollY=Math.min(view.innerHeight,view.scrollY+top)
    }
    return {id:7}
  }
  w.chrome={permissions:{request:async()=>true},
    tabs:{create:navigate,get:async()=>({url:tab.window.location.href}),update:(id,args)=>navigate(args)},
    scripting:{executeScript:async ({target,func,args})=>{
      assert.equal(target.tabId,7)
      const view=tab.window
      const result=view.eval("("+func.toString()+")")(...args)
      if (view.jobAgentBadge && func.name==="showProgress") onStep?.(view)
      return [{result}]
    }}}
  el("auto").click()
  el("start").click()
  return {visits,steps,view:()=>tab.window}
}

test("each board scrolls smoothly and finishes its own pages in order with live totals",async()=>{
  const ctx=load(), {w,el}=ctx
  const messages=[]
  el("expand").checked=false
  el("pages").value="2"
  const {visits,steps,view}=simulate(ctx,win=>messages.push(win.jobAgentBadge.textContent))
  await finished(el)
  assert.equal(el("errors").textContent,"")
  assert.deepEqual(visits,["linkedin.com/jobs/view/","indeed.com/viewjob","wellfound.com/jobs/"].flatMap(board=>[[board,1],[board,2]]))
  assert.equal(steps.length,12)
  assert.ok(steps.every(([top,behavior])=>top===422 && behavior==="smooth"))
  assert.match(messages[0],/LinkedIn .*1 new · 1 total/s)
  assert.match(messages.at(-1),/Wellfound .*100%.*2 new · 6 total/s)
  assert.equal(view().jobAgentBadge,undefined)
  assert.equal(el("total").textContent,"6")
  assert.equal(el("queue").children.length,3)
  view().close()
  w.close()
})

for (const action of ["stop","navigate"]) test(action+" during scrolling preserves results and prevents the next board",async()=>{
  const ctx=load(), {w,el}=ctx
  const {visits,view}=simulate(ctx,win=>{
    if (action==="stop") el("stop").click()
    else win.history.replaceState({},"","/search?q=unrelated")
  })
  await finished(el)
  assert.equal(visits.length,1)
  assert.equal(el("total").textContent,"1")
  assert.match(el("progress").textContent,/Stopped/)
  assert.equal(el("copy").disabled,false)
  view().close()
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

test("empty Himalayas and sparse pages broaden within the budget and keep date and language",async()=>{
  const ctx=load(), {w,el}=ctx
  for (const box of w.document.querySelectorAll("[name=board]")) box.checked=box.value==="himalayas"
  el("lang").value="en"
  const searches=[]
  const {view}=simulate(ctx,null,url=>{
    searches.push(url.searchParams)
    if (searches.length===1) return '<div id="topstuff">Your search did not match any documents.</div>'
    const link='<a href="https://himalayas.app/companies/example/jobs/intern">Intern</a>'
    return '<div id="search">'+link+(searches.length===3 ? link.replace("/intern","/other"):"")+'</div>'
  })
  await finished(el)
  assert.equal(el("errors").textContent,"")
  assert.deepEqual(searches.map(q=>q.get("q")),[
    "Backend developer intern Morocco inurl:jobs site:himalayas.app",
    "Backend intern (Morocco OR Maroc) inurl:jobs site:himalayas.app",
    "Backend intern remote inurl:jobs site:himalayas.app"])
  assert.ok(searches.every(q=>q.get("tbs")==="qdr:w" && q.get("lr")==="lang_en"))
  assert.equal(el("total").textContent,"2")
  assert.match(el("queue").textContent,/Remote · no location/)
  assert.match(el("results").lastElementChild.textContent,/Remote · no location/)
  assert.match(el("progress").textContent,/Any time/)
  view().close()
  w.close()
})

test("five unique links keep the original search, even with broadening enabled",async()=>{
  const ctx=load(), {w,el}=ctx
  for (const box of w.document.querySelectorAll("[name=board]")) box.checked=box.value==="linkedin"
  const {visits,view}=simulate(ctx,null,()=>'<div id="search">'+Array.from({length:5},(_,i)=>
    '<a href="https://www.linkedin.com/jobs/view/'+i+'">Job</a>').join("")+'</div>')
  await finished(el)
  assert.equal(visits.length,1)
  assert.equal(el("total").textContent,"5")
  view().close()
  w.close()
})
