import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { StartupSettings } from "./StartupSettings"

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

function mount() {
  return render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><StartupSettings/></MemoryRouter></QueryClientProvider>)
}

it("reads and confirms persistent Linux startup without changing the running service", async () => {
  let enabled = false
  const calls: unknown[] = []
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false)
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    expect(url).toBe("/api/profile/settings/autostart")
    if (options.method === "POST") {
      calls.push(JSON.parse(String(options.body)))
      enabled = JSON.parse(String(options.body)).enabled
    }
    return Response.json({ available: true, enabled, message: null })
  })
  mount()
  const toggle = await screen.findByRole("switch", { name: "Start JobAgent at login" })
  expect(toggle.getAttribute("aria-checked")).toBe("false")
  fireEvent.click(toggle)
  expect(calls).toEqual([])
  expect(confirm).toHaveBeenCalledOnce()
  confirm.mockReturnValue(true)
  fireEvent.click(toggle)
  await screen.findByText("Automatic startup enabled.")
  expect(toggle.getAttribute("aria-checked")).toBe("true")
  fireEvent.click(toggle)
  await screen.findByText("Automatic startup disabled.")
  expect(toggle.getAttribute("aria-checked")).toBe("false")
  expect(calls).toEqual([{ enabled: true }, { enabled: false }])
})

it("disables the switch when the installation is unavailable or the profile is locked", async () => {
  const fetch = vi.fn(async () => Response.json({ available: false, enabled: null, message: "Installed service unavailable." }))
  vi.stubGlobal("fetch", fetch)
  mount()
  expect(await screen.findByText("Installed service unavailable.")).toBeTruthy()
  expect((screen.getByRole("switch") as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole("switch"))
  expect(fetch).toHaveBeenCalledOnce()
  cleanup()
  vi.stubGlobal("fetch", async () => Response.json({ detail: "Locked" }, { status: 401 }))
  mount()
  expect(await screen.findByRole("link", { name: /Unlock My profile/ })).toBeTruthy()
  expect((screen.getByRole("switch") as HTMLButtonElement).disabled).toBe(true)
})

it("reports a failed change and rereads actual system state instead of guessing", async () => {
  let reads = 0
  vi.spyOn(window, "confirm").mockReturnValue(true)
  vi.stubGlobal("fetch", async (_url: string, options: RequestInit) => {
    if (options.method === "POST") return Response.json({ detail: "Could not verify." }, { status: 503 })
    reads++
    return Response.json({ available: true, enabled: false, message: null })
  })
  mount()
  const toggle = await screen.findByRole("switch")
  fireEvent.click(toggle)
  expect(await screen.findByText("Could not verify.")).toBeTruthy()
  await waitFor(() => expect(reads).toBe(2))
  expect(toggle.getAttribute("aria-checked")).toBe("false")
})
