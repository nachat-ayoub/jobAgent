const el = id => document.getElementById(id)
const paths = {
  himalayas: "himalayas.app/companies/",
  linkedin: "linkedin.com/jobs/view/",
  indeed: "indeed.com/viewjob",
  wellfound: "wellfound.com/jobs/",
  stagiaires: "stagiaires.ma/stage-emploi-maroc/",
}
const items = new Map()
let run
const clean = (value, n) => typeof value === "string" ? value.replace(/\s+/g, " ").trim().slice(0, n) : ""
function pause(ms) {
  const signal = run.signal
  return new Promise(resolve => {
    function done() {
      clearTimeout(timer)
      signal.removeEventListener("abort", done)
      resolve()
    }
    const timer = setTimeout(done, ms)
    if (signal.aborted) done()
    else signal.addEventListener("abort", done, {once:true})
  })
}

function listing(source, raw) {
  if (typeof raw !== "string" || raw.length > 2048 || /[\\\s]/.test(raw)) return
  let url
  try { url = new URL(raw) } catch { return }
  if (url.protocol !== "https:" || url.username || url.password || url.port) return
  const host = url.hostname, path = url.pathname.replace(/\/$/, "")
  const jk = url.searchParams.get("jk") || ""
  if (source === "indeed" && /^(?:(?:www|[a-z]{2})\.)?indeed\.com$/.test(host)
      && path === "/viewjob" && /^[a-f0-9]{8,32}$/i.test(jk))
    return "https://www.indeed.com/viewjob?jk=" + jk.toLowerCase()
  if (source === "linkedin" && /(^|\.)linkedin\.com$/.test(host)) {
    const id = path.match(/^\/jobs\/view\/(?:[^/]+-)?(\d{1,18})$/)?.[1]
    if (id) return "https://www.linkedin.com/jobs/view/" + id
  }
  if (source === "wellfound" && /^(www\.)?wellfound\.com$/.test(host) && /^\/jobs\/\d{1,18}(?:-[a-z0-9-]{1,250})?$/i.test(path))
    return "https://wellfound.com" + path
  if (source === "stagiaires" && /^(www\.)?stagiaires\.ma$/.test(host) && /^\/stage-emploi-maroc\/\d{1,18}(?:-[\w%-]+)?$/.test(path))
    return "https://www.stagiaires.ma" + path
  if (source === "himalayas" && host === "himalayas.app" && /^\/companies\/[\w-]+\/jobs\/[\w-]+$/.test(path))
    return "https://himalayas.app" + path
}

function update() {
  const count = [...items.values()].filter(entry => entry.box.checked).length
  el("total").textContent = items.size
  el("all").checked = count > 0 && count === items.size
  el("all").indeterminate = count > 0 && count < items.size
  el("all").disabled = !items.size
  el("copy").textContent = "Copy selected (" + count + ")"
  el("copy").disabled = !count || !!run
  el("clear").disabled = !items.size || !!run
  el("fallback").hidden = true
}

function add(job) {
  const key = ["wellfound","stagiaires"].includes(job.source) ? job.url.replace(/(\/(?:jobs|stage-emploi-maroc)\/\d+)-.*$/, "$1") : job.url
  if (items.has(key)) return
  const card = document.createElement("article"), box = document.createElement("input")
  box.type = "checkbox"
  box.checked = true
  box.setAttribute("aria-label", "Include " + job.title)
  box.onchange = update
  const body = document.createElement("div"), link = document.createElement("a")
  link.href = job.url
  link.rel = "noreferrer"
  link.target = "_blank"
  link.textContent = job.title
  const meta = document.createElement("small"), excerpt = document.createElement("p")
  const search = sessions[current]
  const origin = search?.board === job.source && search.label !== "Original" ? search.label : ""
  meta.textContent = [job.source,origin,job.company,job.location,job.published].filter(Boolean).join(" · ")
  excerpt.textContent = job.description.slice(0,200)
  body.append(link,meta,excerpt)
  card.append(box,body)
  items.set(key,{job,box})
  el("results").append(card)
  update()
}

const selected = () => new FormData(el("search")).getAll("board")
const google = "https://www.google.com"
function searches(board, role) {
  const place = el("place").value.trim()
  const domain = paths[board].split("/")[0]
  const scope = board === "himalayas" ? "inurl:jobs site:himalayas.app" : "site:"+paths[board]
  const variants = new Map()
  function include(label, keywords, location, site) {
    const q = [keywords,location,site].filter(Boolean).join(" ")
    if (variants.has(q)) return
    const url = new URL("/search",google)
    url.searchParams.set("q",q)
    if (el("age").value) url.searchParams.set("tbs","qdr:"+el("age").value)
    if (el("lang").value) url.searchParams.set("lr","lang_"+el("lang").value)
    variants.set(q,{url,label})
  }
  include("Original",role,place,scope)
  if (el("expand").checked) {
    // Preserve role-specific terms and seniority. Leave advanced Google syntax intact.
    const short = /["():+-]/.test(role) ? role :
      role.replace(/\b(developer|engineer|développeur|développeuse)\b/gi," ").replace(/\s+/g," ").trim()
    const keywords = short && !/^(intern(ship)?|stage|junior|senior)$/i.test(short) ? short : role
    const local = /^(morocco|maroc)$/i.test(place) ? "(Morocco OR Maroc)" : place
    const hint = {himalayas:"jobs",linkedin:"view",indeed:"viewjob",wellfound:"jobs",stagiaires:"stage-emploi-maroc"}[board]
    const wide = "inurl:"+hint+" site:"+domain
    include("Broader",keywords,local,wide)
    if (place && !/^(remote|worldwide remote)$/i.test(place)) {
      include("Remote · no location",keywords,"remote",wide)
    }
  }
  return [...variants.values()]
}

// Self-contained so the same parser can run on an inert paste or in Chrome's isolated world.
function readResults(query, root) {
  if (!root) {
    if (location.origin !== "https://www.google.com" || location.pathname !== "/search"
        || new URL(location.href).searchParams.get("q") !== query
        || document.querySelector('#captcha-form,iframe[src*="recaptcha"],form[action*="consent.google"]')) return
    root = document.querySelector("#search, #rso")
    if (!root && (document.querySelector("#topstuff .card-section, #topstuff [role=heading]") ||
        /did not match any documents|aucun résultat|n.a donné aucun résultat/i.test(document.querySelector("#topstuff, #center_col")?.textContent || "")))
      return {rows:[], bottom:true, percent:100, href:location.href, empty:true}
    if (!root) return
  }
  const rows = []
  for (const a of root.querySelectorAll("a[href]")) {
    if (query && a.getBoundingClientRect().top >= innerHeight) continue
    const heading = a.querySelector("h3") || a.closest("h3")
    const card = a.closest(".MjjYud, .g, [data-sokoban-container], article")
    const snippet = card?.querySelector(".VwiC3b, [data-sncf], .IsZvec")
    rows.push({href:a.getAttribute("href").slice(0,2049),
      title:(heading || a).textContent.slice(0,300), description:snippet?.textContent.slice(0,3500)})
    if (rows.length >= 500) break
  }
  if (!query) return rows
  const distance = Math.max(0, document.documentElement.scrollHeight - innerHeight)
  const bottom = scrollY >= distance - 2
  const percent = bottom ? 100 : Math.max(0, Math.floor(100 * scrollY / distance))
  return {rows, bottom, percent, href:location.href,
    next:document.querySelector("a#pnnext, a[rel=next]")?.href}
}

// Runs only in the isolated world of our results tab. The controller supplies
// counts after validation, so the overlay and Collector report the same total.
function showProgress(href, message, advance) {
  let badge = globalThis.jobAgentBadge
  if (!message) {
    badge?.remove()
    delete globalThis.jobAgentBadge
    return true
  }
  if (location.href !== href) return false
  if (!badge) {
    badge = document.createElement("div")
    badge.style.cssText = "position:fixed;right:18px;bottom:20px;z-index:2147483647;pointer-events:none;background:#102722;color:#78f3ce;border:1px solid #368976;border-radius:14px;padding:12px 18px;font:600 14px/1.6 system-ui;white-space:pre-line;box-shadow:0 6px 30px #0004"
    document.body.append(badge)
    globalThis.jobAgentBadge = badge
  }
  badge.textContent = message
  if (advance) window.scrollBy({top:Math.round(innerHeight * 0.55),behavior:"smooth"})
  return true
}

let sessions = [], current = 0
function status(session, label, active = false) {
  session.row.classList.toggle("active",active)
  session.detail.textContent = label + " · " + session.count + " new"
}
function setup(boards, role) {
  current = 0
  el("queue").replaceChildren()
  sessions = boards.map(board => {
    const name = document.querySelector('input[value="'+board+'"]').parentElement.textContent.trim()
    const row = document.createElement("div"), detail = document.createElement("span")
    row.append(name,detail)
    el("queue").append(row)
    const [first,...remaining] = searches(board,role)
    const session = {board,name,row,detail,count:0,remaining,...first}
    status(session,"Waiting")
    return session
  })
}
function resetQueue() {
  sessions = []
  el("broader").hidden = el("next").hidden = true
  el("queue").replaceChildren()
}
el("controls").onchange = resetQueue
async function manual() {
  const session = sessions[current]
  el("broader").hidden = el("next").hidden = true
  await chrome.tabs.create({url:session.url.href})
  if (sessions[current] !== session) return
  status(session,session.label,true)
  if (session.remaining.length) {
    el("broader").textContent = "Try "+session.remaining[0].label.toLowerCase()+" ↗"
    el("broader").hidden = false
  }
  el("progress").textContent = "Copy the "+session.name+" results and paste them below."
  if (sessions[current+1]) {
    el("next").textContent = "Next board · "+sessions[current+1].name+" ↗"
    el("next").hidden = false
  }
}
el("broader").onclick = async () => {
  const session = sessions[current]
  Object.assign(session,session.remaining.shift())
  try { await manual() }
  catch (err) { el("errors").textContent = err.message }
}
el("next").onclick = async () => {
  status(sessions[current],"Done")
  current++
  try { await manual() }
  catch (err) { el("errors").textContent = err.message }
}

function ingest(rows, boards) {
  for (const row of rows) {
    if (items.size >= 100) break
    let target
    try { target = new URL(row.href,google) } catch { continue }
    const raw = target.origin === google && target.pathname === "/url"
      ? target.searchParams.get("url") || target.searchParams.get("q") : target.href
    for (const source of boards) {
      const url = listing(source,raw)
      if (!url) continue
      add({source,url,title:clean(row.title,300) || url,description:clean(row.description,3500)})
      break
    }
  }
}

el("paste").onbeforeinput = event => event.preventDefault()
el("paste").onpaste = event => {
  event.preventDefault()
  const session = sessions[current]
  const boards = session ? [session.board] : selected()
  if (!boards.length) {
    el("errors").textContent = "Select at least one board before pasting."
    return
  }
  el("errors").replaceChildren()
  const before = items.size
  const template = document.createElement("template")
  template.innerHTML = event.clipboardData.getData("text/html").slice(0,4000000)
  ingest(readResults(null,template.content),boards)
  const links = event.clipboardData.getData("text/plain").slice(0,1000000).match(/https:\/\/[^\s<>"']+/g) || []
  ingest(links.slice(0,500).map(href=>({href})),boards)
  if (session) {
    session.count += items.size-before
    status(session,session.label,true)
  }
  el("progress").textContent = items.size === 100 ? "Batch full. Copy and clear to continue." :
    items.size === before ? "No new direct job links from the selected boards. Try copying the full results page." :
    (items.size-before)+" new jobs. Paste another page or copy your selection."
}

async function navigate(tabId, previous, url, signal) {
  const tab = await chrome.tabs.get(tabId)
  if (signal.aborted) return
  if (tab.url !== previous || tab.status === "loading" || tab.pendingUrl)
    throw Error("Search tab changed. Collection stopped.")
  await chrome.tabs.update(tabId,{url})
}

async function follow(tabId, session, limit, signal) {
  let query = session.url.searchParams.get("q")
  const visited = new Set()
  const target = {tabId}
  for (let page=1; page<=limit && !signal.aborted; page++) {
    let stable = 0, ready = false, result
    const stepLabel = session.name+" ("+(current+1)+"/"+sessions.length+") · "+session.label+" · Page "+page+"/"+limit
    el("progress").textContent = stepLabel+" · Loading…"
    status(session,"Loading",true)
    for (let step=0; step<60; step++) {
      await pause(ready ? Number(el("pace").value) : 700)
      if (signal.aborted) return
      const tab = await chrome.tabs.get(tabId)
      if (signal.aborted) return
      if (!ready && (tab.status === "loading" || tab.url === "about:blank")) {
        if (step >= 25) throw Error("Google did not finish loading.")
        continue
      }
      if (!tab.url || new URL(tab.url).searchParams.get("q") !== query || visited.has(tab.url)
          || (ready && tab.url !== result.href))
        throw Error("Search tab changed or access was interrupted. Collection stopped.")
      ready = true
      const [frame] = await chrome.scripting.executeScript({target,func:readResults,args:[query]})
      if (signal.aborted) return
      result = frame?.result
      if (!result) throw Error("No readable Google results. Check the tab for a consent or verification page.")
      session.href = result.href
      if (result.empty) break
      const before = items.size
      ingest(result.rows,[session.board])
      session.count += items.size-before
      const label = session.label+" · Page "+page+" · "+result.percent+"%"
      status(session,label,true)
      const message = stepLabel+" · "+result.percent+"%\n"+session.count+" new · "+items.size+" total"
      el("progress").textContent = message.replace("\n"," · ")
      if (items.size >= 100) return "Batch full"
      const [shown] = await chrome.scripting.executeScript({target,func:showProgress,
        args:[result.href,"JobAgent · "+message,!result.bottom]})
      if (signal.aborted) return
      if (!shown?.result) throw Error("Search tab changed. Collection stopped.")
      stable = result.bottom && before === items.size ? stable+1 : 0
      if (stable >= 2) {
        visited.add(result.href)
        break
      }
    }
    if (!result.empty && stable < 2) return "Scroll limit"
    if (page < limit && session.count < 5 && session.remaining.length) {
      Object.assign(session,session.remaining.shift())
      query = session.url.searchParams.get("q")
      await navigate(tabId,result.href,session.url.href,signal)
      continue
    }
    if (!result.next) return session.count ? "Done" : "No new links"
    if (page === limit) return "Page limit"
    const next = new URL(result.next)
    if (next.origin !== google || next.pathname !== "/search" || next.username || next.password ||
        next.searchParams.get("q") !== query || visited.has(next.href)) return "Done"
    await navigate(tabId,result.href,next.href,signal)
  }
}

async function collect(signal) {
  const tab = await chrome.tabs.create({url:sessions[0].url.href})
  try {
    for (current=0; current<sessions.length && !signal.aborted; current++) {
      const session = sessions[current]
      if (current) {
        await navigate(tab.id,sessions[current-1].href,session.url.href,signal)
        if (signal.aborted) return
      }
      const reason = await follow(tab.id,session,Number(el("pages").value),signal)
      if (signal.aborted) return
      status(session,session.label+" · "+reason)
      if (items.size >= 100) return
    }
  } finally {
    const last = sessions[current] || sessions.at(-1)
    if (last?.row.classList.contains("active")) status(last,"Stopped")
    const href = last?.href || sessions[current-1]?.href
    if (href) await chrome.scripting.executeScript({target:{tabId:tab.id},func:showProgress,
      args:[href,"",false]}).catch(()=>{})
    for (const skipped of sessions.slice(current+1)) status(skipped,"Skipped")
    current = sessions.length
  }
}

el("auto").onchange = () => {
  el("start").textContent = el("auto").checked ? "Search & collect ↗" : "Search Google ↗"
}
el("search").onsubmit = async event => {
  event.preventDefault()
  if (run) return
  const boards = selected(), role = el("role").value.trim()
  el("errors").replaceChildren()
  if (!boards.length || !role) {
    el("errors").textContent = "Enter a role and select at least one board."
    return
  }
  if (items.size >= 100) {
    el("errors").textContent = "Copy and clear the full batch before starting a search."
    return
  }
  resetQueue()
  const auto = el("auto").checked
  const before = items.size
  run = new AbortController()
  const {signal} = run
  el("controls").disabled = el("paste").disabled = el("start").hidden = true
  el("stop").hidden = !auto
  update()
  try {
    if (auto && !await chrome.permissions.request({origins:[google+"/*"]}))
      throw Error("Site access declined. Disable automatic collection to use paste mode.")
    if (signal.aborted) return
    setup(boards,role)
    if (!auto) return await manual()
    el("paste").hidden = true
    await collect(signal)
    const added = items.size-before
    const tip = added < 5 && items.size < 100 && el("age").value
      ? " Try Any time under Updated, then verify posting dates." : ""
    el("progress").textContent = (items.size===100 ? "Batch full" : "Finished")+" · "+added+" new jobs."+tip
  } catch (err) {
    if (!signal.aborted) {
      el("errors").textContent = err.message
      el("progress").textContent = "Stopped. You can still paste results below."
    }
  } finally {
    if (signal.aborted) el("progress").textContent = "Stopped. Collected jobs kept."
    run = null
    el("controls").disabled = el("paste").disabled = el("start").hidden = false
    el("paste").hidden = false
    el("stop").hidden = true
    update()
  }
}
el("stop").onclick = () => run?.abort()
el("all").onchange = () => { for (const {box} of items.values()) box.checked = el("all").checked; update() }
el("clear").onclick = () => {
  resetQueue()
  items.clear()
  el("results").replaceChildren()
  el("progress").textContent = "Batch cleared."
  el("errors").replaceChildren()
  el("fallback").value = ""
  update()
}
el("copy").onclick = async () => {
  const jobs = [...items.values()].filter(entry=>entry.box.checked).map(entry=>entry.job)
  const batch = JSON.stringify({format:"jobagent-collector-v1",jobs})
  try {
    await navigator.clipboard.writeText(batch)
    el("progress").textContent = "Copied " + jobs.length + ". Paste into Chrome import in JobAgent."
  } catch {
    const area = el("fallback")
    area.hidden = false
    area.value = batch
    area.select()
    el("progress").textContent = "Press Ctrl+C or ⌘C to copy the selected batch."
  }
}
