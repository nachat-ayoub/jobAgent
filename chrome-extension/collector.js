const el = id => document.getElementById(id)
const paths = {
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

function extract(source, hit) {
  if (!hit || typeof hit !== "object") return
  const feed = source === "himalayas"
  const url = listing(source, feed ? hit.guid : hit.url)
  const title = clean(hit.title, 300)
  if (!title || !url || (feed && hit.expiryDate && Number(hit.expiryDate)*1000 <= Date.now())) return
  const places = hit.locationRestrictions
  const date = feed && Number(hit.pubDate) > 0 && Number(hit.pubDate)*1000 <= Date.now()
    ? new Date(Number(hit.pubDate)*1000).toISOString().slice(0,10) : null
  const location = feed && Array.isArray(places) ? places.join(", ") || "Worldwide remote" : ""
  return {source, url, title, company: feed ? clean(hit.companyName, 200) : "",
    location: clean(location, 200), published: date, description: clean(feed ? hit.excerpt : hit.content, 3500)}
}

async function page(source, term, place, number, signal) {
  const feed = source === "himalayas"
  const endpoint = new URL(feed ? "https://himalayas.app/jobs/api/search" : "http://127.0.0.1:8889/search")
  const options = {credentials:"omit", redirect:"error", cache:"no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)])}
  if (feed) {
    const params = new URLSearchParams({ q:term, page:number, sort:"recent" })
    if (/^(worldwide( remote)?|anywhere|global remote)$/i.test(place)) params.set("worldwide","true")
    else if (/^(morocco|maroc|ma)$/i.test(place)) params.set("country","MA")
    else if (/^(france|fr)$/i.test(place)) params.set("country","FR")
    else if (!/^remote$/i.test(place)) throw Error("Choose Morocco, France, Remote or Worldwide remote for Himalayas.")
    endpoint.search = params
  } else {
    const terms = (term+" "+place).replace(/[^\p{L}\p{N}+#. -]/gu, " ")
    options.method = "POST"
    options.body = new URLSearchParams({q:"site:"+paths[source]+" "+terms, format:"json",
      categories:"general", pageno:number})
  }
  const response = await fetch(endpoint, options)
  if (!response.ok) throw Error("HTTP " + response.status + ". Try later.")
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let text = "", size = 0
  while (true) {
    const {done,value} = await reader.read()
    if (done) break
    size += value.length
    if (size > 4194304) { await reader.cancel(); throw Error("Response too large.") }
    text += decoder.decode(value, {stream:true})
  }
  const data = JSON.parse(text + decoder.decode())
  const rows = feed ? data.jobs : data.results
  if (!Array.isArray(rows)) throw Error("Unexpected response format.")
  if (!rows.length && data.unresponsive_engines?.length) throw Error("Search engines unavailable. Try later.")
  return {rows: rows.slice(0,100), more: rows.length > 0 && (!feed || number*20 < data.totalCount)}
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
  if (el("scroll").checked) el("results").scrollTop = el("results").scrollHeight
}

// This function executes in an isolated world on the local results page only.
function readLocalResults(scroll) {
  if (location.origin !== "http://127.0.0.1:8889" || location.pathname !== "/search")
    throw Error("The results tab changed.")
  const links = Array.from(document.querySelectorAll("#results article.result")).slice(0,100)
  const rows = []
  for (const card of links) {
    const anchor = card.querySelector("h3 a[href], h2 a[href]")
    if (anchor) rows.push({url:anchor.href.slice(0,2049), title:anchor.textContent.slice(0,300),
      content:(card.querySelector(".content")?.textContent || "").slice(0,3500)})
  }
  if (scroll) window.scrollBy({top: Math.max(300, innerHeight * 0.85), behavior:"instant"})
  return {rows, bottom: innerHeight + scrollY >= document.documentElement.scrollHeight - 2}
}

async function collectOpen(boards, signal) {
  const tabs = await chrome.tabs.query({currentWindow:true, url:"http://127.0.0.1/*"})
  const results = tabs.filter(tab => {
    const url = new URL(tab.url)
    return url.origin === "http://127.0.0.1:8889" && url.pathname === "/search"
  })
  if (results.length !== 1) throw Error("Open exactly one local SearXNG results tab in this window.")
  const seen = new Set()
  let idle = 0
  for (let step = 0; step < 25 && !signal.aborted && items.size < 100; step++) {
    const scroll = el("scroll").checked
    const [{result}] = await chrome.scripting.executeScript({
      target:{tabId:results[0].id}, func:readLocalResults, args:[scroll],
    })
    if (!result) throw Error("Could not read local search results.")
    const previous = seen.size
    for (const row of result.rows) {
      if (signal.aborted || items.size >= 100) return
      if (seen.has(row.url)) continue
      seen.add(row.url)
      for (const board of boards) {
        const job = extract(board, row)
        if (job) { add(job); break }
      }
    }
    idle = result.bottom && previous === seen.size ? idle+1 : 0
    if (!scroll || idle >= 2) break
    await pause(450)
  }
}

el("search").onsubmit = event => { event.preventDefault(); collect(false) }
el("capture").onclick = () => collect(true)
async function collect(openPage) {
  if (run) return
  const boards = new FormData(el("search")).getAll("board")
  const role = el("role").value.trim(), place = el("place").value.trim()
  if (openPage && !boards.some(board => board in paths)) {
    el("progress").textContent = "Choose at least one indexed board to collect from your open search."
    return
  }
  if (!boards.length || (!openPage && (!role || !place))) {
    el("progress").textContent = "Enter a role and location and choose at least one source."
    return
  }
  run = new AbortController()
  const signal = run.signal, before = items.size, limit = Number(el("pages").value)
  el("errors").replaceChildren()
  el("controls").disabled = el("capture").hidden = el("start").hidden = true
  el("stop").hidden = false
  update()
  try {
    if (openPage) {
      el("progress").textContent = "Reading the local search results…"
      try { await collectOpen(boards.filter(board=>board in paths),signal) }
      catch (err) { el("errors").textContent = err.message }
      return
    }
    const active = new Set(boards)
    for (let i=1; i<=limit && active.size; i++) {
      for (const board of active) {
        if (signal.aborted || items.size >= 100) return
        el("progress").textContent = board + " · page " + i + " of " + limit
        try {
          const {rows,more} = await page(board,role,place,i,signal)
          for (const hit of rows) {
            if (signal.aborted || items.size >= 100) return
            const job = extract(board,hit)
            if (job) { add(job); await pause(70) }
          }
          if (!more) active.delete(board)
        } catch (err) {
          if (signal.aborted) return
          active.delete(board)
          const line = document.createElement("div")
          line.textContent = board + " · " + (err instanceof TypeError ? (board === "himalayas"
            ? "Could not reach Himalayas." : "Check local SearXNG on port 8889.") : err.message)
          el("errors").append(line)
        }
        if (active.size && (i<limit || board !== boards.at(-1))) await pause(1000)
      }
      if (active.size && i<limit && !signal.aborted) await pause(active.has("himalayas") ? 6000 : 2000)
    }
  } finally {
    el("progress").textContent = (signal.aborted ? "Stopped" : items.size >= 100 ? "Batch full" : "Finished")
      + " · " + (items.size-before) + " new links. Review results before copying."
    run = null
    el("controls").disabled = el("capture").hidden = el("start").hidden = false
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
