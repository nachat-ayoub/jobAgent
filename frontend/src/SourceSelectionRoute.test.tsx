import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"
import { sourceSelectionKey } from "@/lib/source-selection"

afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals() })
const config = { keyword: "Synthetic internship", location: "Morocco", kind: "internship", days: 7, months: 0, skill: "", limit: 5, sources: ["jobicy"] }
const catalog = { alten: "ALTEN", jooble: "Jooble", jobicy: "Jobicy", paused: "Paused feed", cooling: "Cooling feed", blocked: "Manual only" }
const createModes = () => ({ alten: "active", jooble: "active", jobicy: "active", paused: "paused", cooling: "active", blocked: "disabled" })
function workspace(previousSources = ["paused", "gone"]) {
  const modes: Record<string, string> = createModes()
  const posts: [string, {mode?: string}][] = []
  let fail = false
  return {
    posts, modes, failNext: () => { fail = true },
    mount() {
      vi.stubGlobal("WebSocket", class { close() {} })
      vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
        if (opts.method === "POST") {
          const body = JSON.parse(String(opts.body))
          posts.push([url, body])
          if (fail) { fail = false; return Response.json({ detail: "Unable to update source" }, {status: 503}) }
          const id = url.match(/sources\/([^/]+)\/mode$/)?.[1]
          if (id) modes[id] = body.mode
          return Response.json({ id: 1 })
        }
        const sources = Object.fromEntries(Object.entries(modes).map(([id, mode]) => [id, { mode,
          ...(id === "jooble" ? { configured:true,budget:25,used:0 } : {}),
          ...(id === "cooling" ? { available:Date.now()/1000+240 } : {}),
          ...(id === "blocked" ? { allowed:false,configured:false,access:"manual_only" } : {}),
          ...(id === "alten" ? { checked:Date.now()/1000-120 } : {}),
        }]))
        const data = url.includes("/api/health") ? { status: "ready", database: "connected" }
          : url.endsWith("/config") ? { defaults: config, previous: { ...config, sources: previousSources }, sources: catalog, keywords: [], locations: [], skills: [] }
          : url.endsWith("/sources") ? sources
          : url.endsWith("/presets") ? [{ id: 7, name: "My preset", config: { ...config, sources: ["jooble", "paused"] } }]
          : url.includes("/jobs?") ? { items: [], total: 0 } : []
        return Response.json(data)
      })
      const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/discovery"]}><App/></MemoryRouter></QueryClientProvider>)
    },
  }
}
async function openConfiguration() {
  fireEvent.click(await screen.findByRole("button", { name: "Configure search" }))
  await waitFor(() => expect(screen.getByRole("switch", { name: "ALTEN enabled" })).toHaveProperty("disabled", false))
}
function cardOrder() {
  return Array.from(document.querySelectorAll(".discovery-source .source-name")).map(el => el.textContent)
}
const toggle = (name: string) => screen.getByRole("switch", {name: name + " enabled"})
async function flip(name: string, on: boolean) {
  fireEvent.click(toggle(name))
  await waitFor(() => {
    expect(toggle(name).getAttribute("aria-checked")).toBe(String(on))
    expect(toggle(name)).toHaveProperty("disabled", false)
  })
}
it("groups enabled cards first, persists the owner mode and draft before submission across navigation and reload", async () => {
  const w = workspace(["jobicy"])
  const mounted = w.mount()
  await openConfiguration()
  expect(cardOrder()).toEqual(["Jobicy", "ALTEN", "Jooble", "Paused feed", "Cooling feed", "Manual only"])
  expect(await screen.findByText("2 minutes ago")).toBeTruthy()
  await flip("ALTEN",true)
  await flip("Jobicy",false)
  expect(cardOrder()).toEqual(["ALTEN", "Jooble", "Jobicy", "Paused feed", "Cooling feed", "Manual only"])
  expect(localStorage.getItem(sourceSelectionKey)).toBe('["alten"]')
  expect(w.posts).toEqual([
    [expect.stringContaining("/sources/alten/mode"), {mode:"active"}],
    [expect.stringContaining("/sources/jobicy/mode"), {mode:"disabled"}],
  ])
  fireEvent.click(screen.getByRole("link", { name: "Overview" }))
  fireEvent.click(screen.getByRole("navigation", { name: "Main navigation" }).querySelector("a[href='/discovery']")!)
  await openConfiguration()
  expect(toggle("ALTEN").getAttribute("aria-checked")).toBe("true")
  expect(toggle("Jobicy").getAttribute("aria-checked")).toBe("false")
  await flip("Cooling feed", true)
  expect(cardOrder().slice(0, 2)).toEqual(["ALTEN", "Cooling feed"])
  expect(screen.getByText("Queued until available")).toBeTruthy()
  mounted.unmount()
  w.mount()
  await openConfiguration()
  expect(toggle("Cooling feed").getAttribute("aria-checked")).toBe("true")
  expect(localStorage.getItem(sourceSelectionKey)).toBe('["alten","cooling"]')
})
it("loads saved and previous drafts without changing global mode or saved presets; paused is off and can explicitly be enabled", async () => {
  const w = workspace(); w.mount()
  await openConfiguration()
  await screen.findByText("My preset")
  fireEvent.change(screen.getByLabelText("Saved configuration"), { target: { value: "7" } })
  expect(cardOrder()[0]).toBe("Jooble")
  expect(toggle("Paused feed").getAttribute("aria-checked")).toBe("false")
  expect(toggle("Jooble").getAttribute("aria-checked")).toBe("true")
  expect(localStorage.getItem(sourceSelectionKey)).toBe('["jooble"]')
  expect(w.posts).toEqual([])
  fireEvent.click(screen.getByRole("button", { name: "Use last search" }))
  expect(localStorage.getItem(sourceSelectionKey)).toBe("[]")
  expect(screen.getByRole("button", { name: "Search now" })).toHaveProperty("disabled", true)
  await flip("Paused feed", true)
  expect(w.modes.paused).toBe("active")
  await flip("Paused feed", false)
  expect(localStorage.getItem(sourceSelectionKey)).toBe("[]")
  expect(w.modes.paused).toBe("disabled")
  expect(toggle("Manual only")).toHaveProperty("disabled", true)
  fireEvent.click(toggle("Manual only"))
  expect(w.posts).toHaveLength(2)
  expect(screen.getByRole("button", { name: "Search now" })).toHaveProperty("disabled", true)
})
it("keeps previous selection if a mode update is rejected", async () => {
  const w = workspace(["jobicy"]); w.mount()
  await openConfiguration()
  w.failNext()
  fireEvent.click(toggle("Jobicy"))
  expect((await screen.findByRole("alert")).textContent).toContain("Unable to update source")
  expect(toggle("Jobicy").getAttribute("aria-checked")).toBe("true")
  expect(localStorage.getItem(sourceSelectionKey)).toBeNull()
})

it("restores the latest recorded search sources when no local draft exists", async () => {
  const w = workspace(["alten", "gone"])
  w.mount()
  await openConfiguration()
  expect(toggle("ALTEN").getAttribute("aria-checked")).toBe("true")
  expect(toggle("Jobicy").getAttribute("aria-checked")).toBe("false")
  expect(cardOrder()[0]).toBe("ALTEN")
  expect(w.posts).toEqual([])
})
