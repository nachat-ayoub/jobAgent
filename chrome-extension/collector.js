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
  meta.textContent = [job.source,job.company,job.location,job.published].filter(Boolean).join(" · ")
  excerpt.textContent = job.description.slice(0,200)
  body.append(link,meta,excerpt)
  card.append(box,body)
  items.set(key,{job,box})
  el("results").append(card)
  update()
}

const selected = () => new FormData(el("search")).getAll("board")
const google = "https://www.google.com"
function searchUrl(boards, role) {
  const url = new URL("/search", google)
  const sites = boards.map(board => "site:" + paths[board]).join(" OR ")
  url.searchParams.set("q", [role,el("place").value.trim(),"("+sites+")"].filter(Boolean).join(" "))
  if (el("age").value) url.searchParams.set("tbs","qdr:"+el("age").value)
  if (el("lang").value) url.searchParams.set("lr","lang_"+el("lang").value)
  return url
}

// Self-contained so the same parser can run on an inert paste or in Chrome's isolated world.
function readResults(query, root) {
  if (!root) {
    if (location.origin !== "https://www.google.com" || location.pathname !== "/search"
        || new URL(location.href).searchParams.get("q") !== query
        || document.querySelector('#captcha-form,iframe[src*="recaptcha"],form[action*="consent.google"]')) return
    root = document.querySelector("#search, #rso")
    if (!root) return
  }
  const rows = []
  for (const a of root.querySelectorAll("a[href]")) {
    const heading = a.querySelector("h3") || a.closest("h3")
    const card = a.closest(".MjjYud, .g, [data-sokoban-container], article")
    const snippet = card?.querySelector(".VwiC3b, [data-sncf], .IsZvec")
    rows.push({href:a.getAttribute("href").slice(0,2049),
      title:(heading || a).textContent.slice(0,300), description:snippet?.textContent.slice(0,3500)})
    if (rows.length >= 500) break
  }
  if (!query) return rows
  window.scrollBy({top: Math.max(300,innerHeight * 0.85), behavior:"instant"})
  return {rows, bottom:innerHeight + scrollY >= document.documentElement.scrollHeight - 2,
    next:document.querySelector("a#pnnext, a[rel=next]")?.href}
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
  const boards = selected()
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
  el("progress").textContent = items.size === 100 ? "Batch full. Copy and clear to continue." :
    items.size === before ? "No new direct job links from the selected boards. Try copying the full results page." :
    (items.size-before)+" new jobs. Paste another page or copy your selection."
}

async function follow(tabId, url, boards, limit, signal) {
  const query = url.searchParams.get("q")
  const visited = new Set()
  for (let page=1; page<=limit && !signal.aborted; page++) {
    el("progress").textContent = "Collecting page "+page+" of "+limit+". Keep the Google tab open."
    let stable = 0, ready = false, result
    for (let step=0; step<30; step++) {
      await pause(650)
      if (signal.aborted) return
      const tab = await chrome.tabs.get(tabId)
      if (signal.aborted) return
      if (!ready && (tab.status === "loading" || tab.url === "about:blank")) continue
      if (!tab.url || new URL(tab.url).searchParams.get("q") !== query || visited.has(tab.url))
        throw Error("Search tab changed or access was interrupted. Collection stopped.")
      ready = true
      const [frame] = await chrome.scripting.executeScript({target:{tabId},func:readResults,args:[query]})
      if (signal.aborted) return
      result = frame?.result
      if (!result) throw Error("No readable Google results. Check the tab for a consent or verification page.")
      const before = items.size
      ingest(result.rows,boards)
      if (items.size >= 100) return
      stable = result.bottom && before === items.size ? stable+1 : 0
      if (stable >= 2) {
        visited.add(tab.url)
        break
      }
    }
    if (!ready) throw Error("The Google tab did not finish loading.")
    if (stable < 2 || page === limit || !result.next || signal.aborted) return
    const next = new URL(result.next)
    if (next.origin !== google || next.pathname !== "/search" || next.username || next.password ||
        next.searchParams.get("q") !== query || visited.has(next.href)) return
    await chrome.tabs.update(tabId,{url:next.href})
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
  const url = searchUrl(boards,role)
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
    const tab = await chrome.tabs.create({url:url.href})
    if (!auto) {
      el("progress").textContent = "Copy the Google results and paste them below."
      return
    }
    await follow(tab.id,url,boards,Number(el("pages").value),signal)
    el("progress").textContent = (items.size===100 ? "Batch full" : "Finished")+" · "+(items.size-before)+" new jobs."
  } catch (err) {
    if (!signal.aborted) {
      el("errors").textContent = err.message
      el("progress").textContent = "Stopped. You can still paste results below."
    }
  } finally {
    if (signal.aborted) el("progress").textContent = "Stopped. Collected jobs kept."
    run = null
    el("controls").disabled = el("paste").disabled = el("start").hidden = false
    el("stop").hidden = true
    update()
  }
}
el("stop").onclick = () => run?.abort()
el("all").onchange = () => { for (const {box} of items.values()) box.checked = el("all").checked; update() }
el("clear").onclick = () => {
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
