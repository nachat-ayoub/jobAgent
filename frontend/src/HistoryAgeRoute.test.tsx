import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"

afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

it("shows exact and relative dates, marks only the newest run, keeps pagination and full copy reports", async () => {
  const now = Date.now()
  const config = { keyword: "stage", location: "Morocco", kind: "internship", days: 7, months: 0,
    skill: "", limit: 5, sources: ["alten"] }
  const history = Array.from({ length: 10 }, (_, i) => ({
    id: 20 - i, started: new Date(now - (i + 1) * 120_000).toISOString(), status: "completed",
    current: null, config, reports: [],
  }))
  const older = { ...history[0], id: 10, started: new Date(now - 172_800_000).toISOString() }
  vi.stubGlobal("WebSocket", class { close() {} })
  vi.stubGlobal("fetch", async (url: string) => Response.json(
    url.endsWith("/api/health") ? { status: "ready", database: "connected" }
      : url.endsWith("/config") ? { defaults: config, previous: null, keywords: [], locations: [], skills: [], sources: { alten: "ALTEN" } }
      : url.includes("/searches?page=1") ? history
      : url.includes("/searches?page=2") ? [older]
      : url.includes("/jobs?") ? { items: [], total: 0 }
      : url.endsWith("/sources") ? {} : []
  ))
  const clipboard = vi.fn().mockResolvedValue(undefined)
  const original = Object.getOwnPropertyDescriptor(navigator, "clipboard")
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: clipboard } })
  try {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/discovery"]}><App/></MemoryRouter></QueryClientProvider>)
    const first = await screen.findByText("2 minutes ago")
    expect(first.closest("summary")?.textContent).toContain("Latest")
    expect(first.closest("summary")?.querySelector("time")?.getAttribute("datetime")).toBe(history[0].started)
    expect(screen.getAllByText("Latest")).toHaveLength(1)
    fireEvent.click(screen.getByRole("button", { name: "Copy history page" }))
    await waitFor(() => expect(clipboard).toHaveBeenCalledTimes(1))
    expect(clipboard.mock.calls[0][0]).toContain(history[0].started)
    fireEvent.click(screen.getByRole("button", { name: "Older searches" }))
    const age = await screen.findByText("2 days ago")
    const olderSummary = age.closest("summary")!
    expect(within(olderSummary).queryByText("Latest")).toBeNull()
    expect(olderSummary.querySelector("time")?.getAttribute("datetime")).toBe(older.started)
    fireEvent.click(olderSummary)
    fireEvent.click(within(olderSummary.closest("details")!).getByRole("button", { name: "Copy report" }))
    await waitFor(() => expect(clipboard).toHaveBeenCalledTimes(2))
    expect(clipboard.mock.calls[1][0]).toContain("JobAgent discovery run #10")
    expect(clipboard.mock.calls[1][0]).toContain(older.started)
    fireEvent.click(screen.getByRole("button", { name: "Newer searches" }))
    expect(await screen.findByText("Latest")).toBeTruthy()
  } finally {
    if (original) Object.defineProperty(navigator, "clipboard", original)
    else Reflect.deleteProperty(navigator, "clipboard")
  }
})
