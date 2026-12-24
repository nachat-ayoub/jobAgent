import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent, waitFor, within } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { Discovery, JobDetails } from "./Discovery"
import { Agent } from "@/components/CVProvider"

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.unstubAllGlobals()
})
it("submits the edited query with profile defaults and lists persisted jobs", async () => {
  const requests: unknown[] = []
  const defaults = {
    keyword: "Stage PFE",
    location: "Morocco",
    kind: "pfe",
    days: 30,
    months: 0,
    skill: "",
    limit: 2,
    sources: ["devoteam"],
  }
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") {
      requests.push(JSON.parse(String(opts.body)))
      return Response.json({ id: 1 })
    }
    if (url.endsWith("/config"))
      return Response.json({
        defaults,
        previous: null,
        locations: [],
        keywords: [],
        skills: [],
        sources: { devoteam: "Devoteam" },
      })
    if (url.includes("/jobs?"))
      return Response.json({
        items: [{ id: 2, title: "Synthetic internship", company: "Example", state: "shortlisted" }],
        total: 1,
      })
    return Response.json([])
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Discovery />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.click(await screen.findByRole("button", {name:"Configure search"}))
  fireEvent.change(await screen.findByLabelText(/Keywords · one per line/), {
    target: { value: "Software intern\nStage PFE" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() =>
    expect(requests).toEqual([
      expect.objectContaining({ keywords: ["Software intern", "Stage PFE"], locations: ["Morocco"] }),
    ]),
  )
  expect((await screen.findByRole("link", { name: "Synthetic internship" })).getAttribute("href")).toBe(
    "/jobs/2",
  )
})

it("loads saved locations, queues a cooling source and saves an external link locally", async () => {
  const posts: [string, unknown][] = []
  const defaults = {
    keyword: "stage",
    location: "Morocco",
    sources: ["alten"],
    days: 0,
    months: 0,
    limit: 1,
    kind: "internship",
    skill: "",
  }
  const config = { ...defaults, keywords: ["stage", "intern"], locations: ["Morocco", "Remote"] }
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      posts.push([url, JSON.parse(String(options.body))])
      return Response.json({ id: 11, created: true })
    }
    if (url.endsWith("/config"))
      return Response.json({
        defaults,
        previous: null,
        sources: { alten: "ALTEN", nuitee: "Nuitée" },
        skills: [],
        keywords: [],
        locations: [],
      })
    if (url.endsWith("/presets"))
      return Response.json([{ id: 3, name: "Bilingual internships", config }])
    if (url.endsWith("/sources"))
      return Response.json({
        nuitee: {
          checked: 1,
          error: "HTTP 429: provider rate limit",
          available: Date.now() / 1000 + 240,
        },
      })
    if (url.includes("/jobs?")) return Response.json({ items: [], total: 0 })
    return Response.json([])
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Discovery />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.click(await screen.findByRole("button", {name:"Configure search"}))
  await screen.findByText("Bilingual internships")
  fireEvent.change(screen.getByLabelText("Saved configuration"), { target: { value: "3" } })
  expect((screen.getByLabelText(/Locations · one per line/) as HTMLTextAreaElement).value).toBe(
    "Morocco\nRemote",
  )
  const coolingToggle = screen.getByRole("switch", { name: "Nuitée enabled" })
  await waitFor(() => expect((coolingToggle as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(coolingToggle)
  await waitFor(() => expect(coolingToggle.getAttribute("aria-checked")).toBe("true"))
  await waitFor(() => expect((screen.getByRole("button", {name:"Search now"}) as HTMLButtonElement).disabled).toBe(false))
  expect(await screen.findByText("Queued until available")).toBeTruthy()
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() =>
    expect(posts.find(([url]) => url.endsWith("/searches"))?.[1]).toMatchObject({
      keywords: ["stage", "intern"],
      locations: ["Morocco", "Remote"],
      sources: ["alten", "nuitee"],
    }),
  )
  fireEvent.click(screen.getByRole("button", { name: "Import a job URL" }))
  fireEvent.change(screen.getByLabelText("Job URL"), { target: { value: "https://example.org/role" } })
  fireEvent.click(screen.getByRole("button", { name: "Save job link" }))
  expect((await screen.findByRole("link", { name: "View opportunity" })).getAttribute("href")).toBe(
    "/jobs/11",
  )
  expect(posts.find(([url]) => url.endsWith("/jobs/manual"))).toEqual([
    "/api/profile/discovery/jobs/manual",
    expect.objectContaining({ url: "https://example.org/role" }),
  ])
})

it("analyzes a job and displays the persisted rule-based evidence", async () => {
  let analyzed = false
  const analysis = {
    score: 50,
    basis: "4 of 8 weighted evidence points",
    status: "Rules only",
    eligibility: "Review flagged requirements",
    matching: ["Python"],
    missing: ["Docker"],
    requirements: [],
    projects: [],
    experience: [],
    unknown: [],
    evidence: [],
    apply: [],
    skip: [],
    adjustments: [],
    highlights: [],
  }
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.endsWith("/analyze") && options.method === "POST") analyzed = true
    return Response.json({
      id: 7,
      title: "Example intern",
      state: "discovered",
      skills: [],
      analysis: analyzed ? analysis : null,
    })
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <JobDetails id="7" />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.click(await screen.findByRole("button", { name: "Analyze job" }))
  expect(await screen.findByText("Match · 50/100")).toBeDefined()
  expect(screen.getByText("Docker")).toBeDefined()
})

it("switches the CV provider in Settings without starting inference", async () => {
  let provider = "codex"
  const posts: string[] = []
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") {
      posts.push(url)
      provider = JSON.parse(String(opts.body)).provider
    }
    return Response.json({provider, model: "example", connection: "Connected"})
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><Agent settings /></MemoryRouter>
    </QueryClientProvider>,
  )
  const select = await screen.findByRole("combobox", { name: "CV provider" })
  fireEvent.change(select, {target: {value: "ollama"}})
  expect(await screen.findByText(/Uses an installed local model/)).toBeDefined()
  fireEvent.change(select, {target: {value: "template"}})
  expect(await screen.findByText(/Uses local rules and templates/)).toBeDefined()
  expect(posts).toEqual(Array(2).fill("/api/profile/discovery/agent/provider"))
})

it("persists a source mode and displays bounded discovery logs", async () => {
  let mode = "active"
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.endsWith("/sources/alten/mode") && options.method === "POST") {
      mode = JSON.parse(String(options.body)).mode
      return Response.json({ source: "alten", mode })
    }
    if (url.endsWith("/config")) return Response.json({
      defaults: { keyword: "stage", location: "Morocco", sources: ["alten"], days: 7, months: 0,
        limit: 2, kind: "internship", skill: "" },
      previous: null, sources: { alten: "ALTEN" }, locations: [], keywords: [], skills: [],
    })
    if (url.endsWith("/sources")) return Response.json({
      alten: { mode, available: 0, checked: null, error: null },
    })
    if (url.includes("/logs?")) return Response.json({
      cap_bytes: 50000000, available: true,
      entries: [{ time: "2026-12-22T10:00:00Z", event: "request_finished", source: "alten", run: 7, status: "rate_limit", rows: 0 }],
    })
    if (url.includes("/jobs?")) return Response.json({ items: [], total: 0 })
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", {name:"Configure search"}))
  const toggle = await screen.findByRole("switch", {name:"ALTEN enabled"})
  await waitFor(() => expect((toggle as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(toggle)
  await waitFor(() => expect(toggle.getAttribute("aria-checked")).toBe("false"))
  expect(mode).toBe("disabled")
  fireEvent.click(screen.getByRole("button", { name: "View logs" }))
  expect(await screen.findByText(/Storage cap: 50 MB/)).toBeTruthy()
  expect(await screen.findByText("Rate limit")).toBeTruthy()
  expect(screen.getByText("Warning", {selector: ".badge"})).toBeTruthy()
  expect(screen.getByText("Rows")).toBeTruthy()
})

it("keeps source selection, modes, and Jooble details independently accessible", async () => {
  const posts: [string, unknown][] = []
  let sourceMode = "active"
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") {
      posts.push([url, JSON.parse(String(opts.body))])
      if (url.endsWith("/mode")) sourceMode = JSON.parse(String(opts.body)).mode
      if (url.endsWith("/test")) return Response.json({ok: true, error: null})
      return Response.json({})
    }
    if (url.endsWith("/config")) return Response.json({
      defaults: {keyword: "stage", location: "Morocco", kind: "internship", days: 7, months: 0, skill: "", limit: 5, sources: ["jooble"]},
      previous: null, locations: [], keywords: [], skills: [],
      sources: {jooble: "Jooble Morocco", employer: "A long employer source with a descriptive feed name"},
    })
    if (url.endsWith("/sources")) return Response.json({
      jooble: {mode: sourceMode, configured: true, budget: 25, used: 2, checked: 1},
      employer: {mode: "active", configured: true, error: "A provider request failed with a lengthy diagnostic message"},
    })
    if (url.includes("/jobs?")) return Response.json({items: [], total: 0})
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", {name: "Configure search"}))
  expect(await screen.findByText("2/25 requests used · Resets at midnight UTC")).toBeDefined()
  expect(screen.getByRole("switch", {name:"Jooble Morocco enabled"}).getAttribute("aria-checked")).toBe("true")
  expect(screen.getByText(/lengthy diagnostic message/)).toBeDefined()
  fireEvent.click(screen.getByRole("button", {name: "Test Jooble connection"}))
  expect(await screen.findByText("Jooble responded. No listings saved by this test.")).toBeDefined()
  fireEvent.click(screen.getByRole("switch", {name: "Jooble Morocco enabled"}))
  await waitFor(() => expect(posts.some(([url, body]) => url.endsWith("/jooble/mode") && (body as {mode: string}).mode === "disabled")).toBe(true))
  await waitFor(() => expect((screen.getByRole("button", {name: "Test Jooble connection"}) as HTMLButtonElement).disabled).toBe(true))
  expect(screen.getByRole("switch", {name:"Jooble Morocco enabled"}).getAttribute("aria-checked")).toBe("false")
})

it("copies full discovery reports without expanding sources and supports retry after clipboard failure", async () => {
  const config = { keyword: "stage", location: "Morocco", keywords: ["stage", "Backend Intern"],
    locations: ["Morocco", "Worldwide remote"], sources: ["jobicy", "nuitee", "alten"], days: 7,
    months: 0, minimum_months: 4, allow_unknown_duration: false, limit: 20, kind: "internship", skill: "" }
  const history = [{
    id: 42, started: "2026-12-22T23:43:57Z", status: "partial", current: null, planned: 12,
    config, jooble_requests: 0,
    reports: [
      { source: "jobicy", keyword: "stage", location: "Morocco", distinct: 0, seen: 6, added: 0, existing: 0, filtered: 6, rejections: { contract: 6 } },
      { source: "jobicy", keyword: "Backend Intern", location: "Worldwide remote", distinct: 0, seen: 6, added: 0, existing: 0, filtered: 6, rejections: { contract: 6 } },
      { source: "nuitee", keyword: "stage", location: "Morocco", distinct: 0, seen: 0, added: 0, existing: 0, filtered: 0, error: "Source unavailable" },
    ],
  }, { id: 41, started: "2026-12-20T10:00:00Z", status: "completed", current: null, config, reports: [] }]
  const writeText = vi.fn().mockRejectedValueOnce(new Error("Denied")).mockResolvedValue(undefined)
  const original = Object.getOwnPropertyDescriptor(navigator, "clipboard")
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } })
  const requests: string[] = []
  vi.stubGlobal("fetch", async (url: string) => {
    requests.push(url)
    if (url.endsWith("/config")) return Response.json({
      defaults: config, previous: null, sources: { jobicy: "Jobicy", nuitee: "Nuitée", alten: "ALTEN" },
      locations: [], keywords: [], skills: [],
    })
    if (url.includes("/searches?")) return Response.json(history)
    if (url.includes("/jobs?")) return Response.json({items: [], total: 0})
    return Response.json(url.endsWith("/sources") ? {} : [])
  })
  try {
    render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
    const pageButton = await screen.findByRole("button", { name: "Copy history page" })
    await waitFor(() => expect((pageButton as HTMLButtonElement).disabled).toBe(false))
    const historyEntry = screen.getByText("partial").closest("details")!
    fireEvent.click(historyEntry.querySelector("summary")!)
    const before = requests.length
    const single = Array.from(historyEntry.querySelectorAll("button")).find(b => b.textContent === "Copy report")!
    fireEvent.click(single)
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Could not copy. Check your browser clipboard permissions and try again.")
    fireEvent.click(single)
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(2))
    expect(await screen.findByText("Copied")).toBeDefined()
    const report = writeText.mock.calls[1][0]
    expect(report).toContain("JobAgent discovery run #42")
    expect(report).toContain("Queries: 3/12")
    expect(report).toContain("minimum duration: 4 months")
    expect(report).toContain("12 contract mismatch")
    expect(report).toContain("Backend Intern · Worldwide remote · 6 examined")
    expect(report).toContain("Error: Source unavailable")
    expect(report).toContain("alten: No completed queries")
    expect(report).not.toContain("run #41")
    expect(historyEntry.querySelector("details")?.open).toBe(false)
    fireEvent.click(pageButton)
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(3))
    expect(writeText.mock.calls[2][0]).toContain("run #42")
    expect(writeText.mock.calls[2][0]).toContain("run #41")
    expect(requests.length).toBe(before)
  } finally {
    if (original) Object.defineProperty(navigator, "clipboard", original)
    else Reflect.deleteProperty(navigator, "clipboard")
  }
})

it("shows source permission separately from independent owner controls", async () => {
  const posts: [string, unknown][] = []
  const status = {
    checked: null, error: null, available: 0, mode: "disabled", allowed: false, configured: false,
    website: "https://www.example.com/jobs", geography: "Morocco",
  }
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      posts.push([url, JSON.parse(String(options.body))])
      return Response.json({ source: "linkedin", mode: "paused" })
    }
    if (url.endsWith("/config")) return Response.json({
      defaults: { keyword: "backend", location: "Morocco", kind: "internship", days: 30, months: 0,
        skill: "", limit: 10, sources: ["jobicy"] },
      previous: null, keywords: [], locations: [], skills: [],
      sources: { jobicy: "Jobicy", linkedin: "LinkedIn", indeed: "Indeed" },
    })
    if (url.endsWith("/sources")) return Response.json({
      linkedin: { ...status, access: "license_required", setup: "Authorization required before search." },
      indeed: { ...status, access: "manual_only", detail: "Manual links only." },
      jobicy: { available: 0, checked: null, error: null, mode: "active" },
    })
    if (url.includes("/jobs?")) return Response.json({ items: [], total: 0 })
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", {name:"Configure search"}))
  expect(await screen.findByText("Manual / native alerts only")).toBeTruthy()
  expect(screen.getByText("Authorization required")).toBeTruthy()
  expect(screen.getByRole("switch", {name:"LinkedIn enabled"})).toHaveProperty("disabled", true)
  expect(screen.getByRole("switch", {name:"Indeed enabled"})).toHaveProperty("disabled", true)
  expect(screen.getByRole("switch", {name:"Jobicy enabled"}).getAttribute("aria-checked")).toBe("true")
  fireEvent.click(screen.getByRole("switch", {name:"LinkedIn enabled"}))
  expect(posts).toEqual([])
})

it("shows live discovery progress, provider cooldown, saved counts, and resumable/cancelled states", async () => {
  const config = { keyword:"stage", location:"Morocco", keywords:["stage", "Backend Intern"], locations:["Morocco"], sources:["jooble", "jobicy"], days:7, months:0, limit:10, kind:"internship", skill:"" }
  const initial = {
    id: 42, started: new Date(Date.now() - 65000).toISOString(), status:"running", current:"jooble · stage · Morocco",
    planned:4, config,
    reports:[{source:"jobicy", keyword:"stage", location:"Morocco", seen:8, added:2, existing:1, filtered:5},
      {source:"jooble", keyword:"stage", location:"Morocco", seen:3, added:1, existing:0, filtered:2, next_offset:10}],
  }
  let history = [{...initial}]
  const requests:string[] = []
  const client = new QueryClient()
  vi.stubGlobal("fetch", async (url:string, options:RequestInit) => {
    if (options.method === "POST") {
      requests.push(url)
      if (url.endsWith("/resume")) history = [{...initial, status:"running", current:"jooble · stage · Morocco"}]
      if (url.endsWith("/cancel")) history = [{...initial, status:"cancelled", current:""}]
      return Response.json({})
    }
    if (url.endsWith("/config")) return Response.json({defaults:config, previous:null, locations:[], keywords:[], skills:[], sources:{jooble:"Jooble Morocco", jobicy:"Jobicy"}})
    if (url.includes("/searches?")) return Response.json(history)
    if (url.endsWith("/sources")) return Response.json({jooble:{mode:"active", configured:true, available: Date.now()/1000+120}})
    if (url.includes("/jobs?")) return Response.json({items:[], total:0})
    return Response.json([])
  })
  render(<QueryClientProvider client={client}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  const card = await screen.findByLabelText("Current discovery search")
  expect(card.textContent).toContain("1 of 4 queries completed")
  expect(card.textContent).toContain("25%")
  expect(card.textContent).toContain("Jooble Morocco")
  expect(card.textContent).toContain("stage · Morocco")
  expect(card.textContent).toContain("Unknown")
  expect(card.textContent).toContain("Elapsed since start")
  expect(card.textContent).toContain("Examined11")
  expect(card.textContent).toContain("New listings3")
  history = [{...initial, current:"Queued for jooble cooldown"}]
  await client.invalidateQueries({queryKey:["discovery","runs"]})
  expect(await screen.findByText(/Provider ready in about/)).toBeDefined()
  history = [{...initial, status:"paused", current:""}]
  await client.invalidateQueries({queryKey:["discovery","runs"]})
  expect(await screen.findByRole("heading", {name:"Discovery paused"})).toBeDefined()
  fireEvent.click(screen.getByRole("button", {name:"Resume search"}))
  expect(await screen.findByRole("heading", {name:"Discovery in progress"})).toBeDefined()
  fireEvent.click(card.querySelector(".search-progress-actions button")!)
  expect(await screen.findByText("Last search cancelled")).toBeDefined()
  expect(requests).toEqual(["/api/profile/discovery/searches/42/resume", "/api/profile/discovery/searches/42/cancel"])
})

it("offers direct, accessible opportunity actions in both results layouts", async () => {
  let state = "discovered"
  const posts: [string, unknown][] = []
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      const body = JSON.parse(String(options.body))
      posts.push([url, body])
      if (url.endsWith("/state")) state = body.state
      return Response.json({})
    }
    if (url.endsWith("/config")) return Response.json({
      defaults: { keyword: "stage", location: "Morocco", sources: ["alten"], days: 7, months: 0,
        limit: 2, kind: "internship", skill: "" },
      previous: null, sources: { alten: "ALTEN" }, locations: [], keywords: [], skills: [],
    })
    if (url.includes("/jobs?")) return Response.json({
      items: [
        { id: 7, title: "Example internship", company: "Example", state, url: "https://example.org/intern" },
        { id: 8, title: "No link internship", state: "discovered" },
      ], total: 2,
    })
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}>
    <MemoryRouter><Discovery /></MemoryRouter>
  </QueryClientProvider>)
  const actions = () => within(screen.getByRole("group", { name: "Actions for Example internship" }))
  await screen.findByRole("group", { name: "Actions for Example internship" })
  expect(actions().queryByText("More")).toBeNull()
  expect(actions().getByRole("button", { name: "Analyze" }).getAttribute("data-variant")).toBe("default")
  expect(actions().getByRole("link", { name: "Open listing (opens in new tab)" }).getAttribute("href")).toBe("https://example.org/intern")
  expect(actions().getByRole("link", { name: /Open listing/ }).getAttribute("rel")).toBe("noopener noreferrer")
  expect(within(screen.getByRole("group", { name: "Actions for No link internship" })).queryByRole("link")).toBeNull()
  fireEvent.click(actions().getByRole("button", { name: "Save" }))
  expect((await actions().findByRole("button", { name: "Remove from saved" })).getAttribute("aria-pressed")).toBe("true")
  await waitFor(() => expect((actions().getByRole("button", { name: "Remove from saved" }) as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(actions().getByRole("button", { name: "Remove from saved" }))
  await actions().findByRole("button", { name: "Save" })
  await waitFor(() => expect((actions().getByRole("button", { name: "Dismiss" }) as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(actions().getByRole("button", { name: "Dismiss" }))
  await actions().findByRole("button", { name: "Restore" })
  fireEvent.click(screen.getByRole("button", { name: "Cards" }))
  await waitFor(() => expect((actions().getByRole("button", { name: "Restore" }) as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(actions().getByRole("button", { name: "Restore" }))
  await actions().findByRole("button", { name: "Dismiss" })
  await waitFor(() => expect((actions().getByRole("button", { name: "Analyze" }) as HTMLButtonElement).disabled).toBe(false))
  fireEvent.click(actions().getByRole("button", { name: "Analyze" }))
  await waitFor(() => expect(posts).toEqual([
    ["/api/profile/discovery/jobs/7/state", {state: "shortlisted"}],
    ["/api/profile/discovery/jobs/7/state", {state: "discovered"}],
    ["/api/profile/discovery/jobs/7/state", {state: "dismissed"}],
    ["/api/profile/discovery/jobs/7/state", {state: "discovered"}],
    ["/api/profile/discovery/jobs/7/analyze", {}],
  ]))
})

it("separates opt-in provisional discovery leads from active matches", async () => {
  const requests: unknown[] = []
  const defaults = { keyword: "backend", location: "Worldwide remote", kind: "internship",
    days: 7, months: 0, minimum_months: 4, skill: "", limit: 10, sources: ["alten"] }
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") { requests.push(JSON.parse(String(opts.body))); return Response.json({ id: 1 }) }
    if (url.endsWith("/config")) return Response.json({ defaults, previous: null, locations: [], keywords: [],
      skills: [], sources: { alten: "Alten" } })
    if (url.includes("/jobs?")) {
      const review = url.includes("relevance=eligibility_review")
      return Response.json({ total: 1, items: [{ id: review ? 2 : 1, title: review ? "Provisional internship" : "Confirmed internship",
        company: "Synthetic", state: "discovered", freshness: "recent", published: "2026-12-01", source: "alten",
        location: "Remote", relevance: "relevant", priority: 4, skills: [], match_score: review ? null : 80, analysis_state: "current",
        ...(review ? { fit_estimate: 87, fit_confidence: 35, fit_status: "provisional", eligibility_review: { reasons: ["unknown_remote", "unknown_duration"] } } : {}) }] })
    }
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  expect(await screen.findByRole("link", { name: "Confirmed internship" })).toBeTruthy()
  fireEvent.click(screen.getByRole("button", { name: "Configure search" }))
  fireEvent.click(screen.getByLabelText("Include unknown or conflicting duration for eligibility review"))
  fireEvent.click(screen.getByLabelText("Include remote roles with unverified worldwide eligibility for review"))
  fireEvent.click(screen.getByRole("button", { name: "Search now" }))
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ allow_unknown_duration: true, allow_unknown_remote: true })))
  fireEvent.click(screen.getByRole("button", { name: "Eligibility review" }))
  expect(await screen.findByRole("link", { name: "Provisional internship" })).toBeTruthy()
  expect(screen.queryByRole("link", { name: "Confirmed internship" })).toBeNull()
  expect(screen.getByRole("meter", {name: "Provisional fit"}).getAttribute("aria-valuenow")).toBe("87")
  expect(screen.getByText("Provisional · 35% coverage")).toBeTruthy()
  expect(screen.getByTitle("Worldwide eligibility unverified · Internship duration unverified")).toBeTruthy()
})

it("shows Tavily free credit limits and tests only on explicit click", async () => {
  const posts: string[] = []
  const defaults = { keyword: "backend", location: "Morocco", kind: "internship",
    days: 30, months: 0, skill: "", limit: 10, sources: ["jobicy"] }
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (opts.method === "POST") {
      posts.push(url)
      return Response.json({ ok: true, error: null })
    }
    if (url.endsWith("/config")) return Response.json({
      defaults, previous: null, locations: [], keywords: [], skills: [],
      sources: { jobicy: "Jobicy", tavily: "Tavily · Web search" },
    })
    if (url.endsWith("/sources")) return Response.json({
      jobicy: { available: 0, checked: null, error: null, mode: "active" },
      tavily: { available: 0, checked: null, error: null, mode: "active", allowed: true,
        configured: true, used: 3, budget: 30, monthly_used: 15, monthly_budget: 1000, run_budget: 10 },
    })
    if (url.includes("/jobs?")) return Response.json({ items: [], total: 0 })
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery /></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", {name:"Configure search"}))
  expect(await screen.findByText("3/30 credits today · Resets at midnight UTC")).toBeTruthy()
  expect(screen.getByText("15/1000 credits this UTC month · 10 per search")).toBeTruthy()
  expect(posts).toEqual([])
  fireEvent.click(screen.getByRole("button", {name:"Test Tavily connection (1 credit)"}))
  expect(await screen.findByText("Tavily responded. No listings saved by this test.")).toBeTruthy()
  expect(posts).toEqual(["/api/profile/discovery/sources/tavily/test"])
})

it("analyzes all eligible saved listings in server batches, including other pages", async () => {
  let requests = 0
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.endsWith("/jobs/analyze-pending") && options.method === "POST") {
      requests++
      return Response.json(requests === 1
        ? {analyzed: 25, remaining: 2, no_profile: false}
        : {analyzed: 2, remaining: 0, no_profile: false})
    }
    if (url.endsWith("/config")) return Response.json({
      defaults: {keyword: "stage", location: "Morocco", kind: "internship", days: 30,
        months: 0, skill: "", limit: 10, sources: ["alten"]},
      sources: {alten: "Alten"}, locations: [], keywords: [], skills: [],
    })
    if (url.includes("/jobs?")) return Response.json({
      items: [{id: 3, title: "Backend internship", company: "Example", state: "discovered",
        analysis_state: requests >= 2 ? "current" : "pending"}],
      total: 27,
    })
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Discovery/></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button", {name: "Analyze all pending"}))
  expect(await screen.findByText("Analyzed 27 opportunities.")).toBeDefined()
  expect(requests).toBe(2)
  expect((await screen.findByRole("link", {name:"View analysis"})).getAttribute("href")).toBe("/jobs/3#job-overview")
  expect(within(screen.getByRole("group", {name:"Actions for Backend internship"})).queryByRole("button", {name:"Analyze"})).toBeNull()
})
