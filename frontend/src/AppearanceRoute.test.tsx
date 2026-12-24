import { afterEach, expect, it, vi } from "vitest"
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { MATCH, MONOGRAM } from "@/assets/brand/geometry"
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"
import { themePresetStorageKey } from "@/lib/theme-presets"

afterEach(() => {
  cleanup()
  localStorage.clear()
  delete document.documentElement.dataset.preset
  delete document.documentElement.dataset.theme
  document.querySelector('meta[name="theme-color"]')?.remove()
  document.querySelector('link[rel="icon"]')?.remove()
  vi.unstubAllGlobals()
})

function mount(path = "/settings") {
  vi.stubGlobal("WebSocket", class { close() {} })
  vi.stubGlobal("fetch", async (url: string) => url.includes("/api/health")
    ? Response.json({ status: "ready", database: "connected", revision: "0001_workspace" })
    : url.includes("/api/activity") ? Response.json([])
      : Response.json({ detail: "Locked" }, { status: 401 }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><App/></MemoryRouter></QueryClientProvider>)
}

it("allows appearance changes before unlocking and retains both preferences across routes and reloads", async () => {
  localStorage.setItem("theme", "light")
  const meta = document.createElement("meta")
  meta.name = "theme-color"
  document.head.append(meta)
  const mounted = mount()
  expect(await screen.findByRole("link", {name: "Appearance"})).toHaveProperty("hash", "#settings-appearance")
  expect(screen.getByRole("radio", { name: "Catppuccin" })).toHaveProperty("checked", true)
  expect(document.documentElement.dataset.preset).toBe("catppuccin")
  fireEvent.click(screen.getByRole("radio", { name: "Twitter" }))
  expect(document.documentElement.dataset.preset).toBe("twitter")
  expect(localStorage.getItem(themePresetStorageKey)).toBe("twitter")
  expect(meta.content).toBe("#ffffff")
  fireEvent.click(screen.getByRole("radio", { name: "Dark" }))
  expect(document.documentElement.dataset.theme).toBe("dark")
  expect(document.documentElement.dataset.preset).toBe("twitter")
  expect(localStorage.getItem("theme")).toBe("dark")
  expect(meta.content).toBe("#000000")
  fireEvent.click(screen.getByRole("button", { name: "Use light theme" }))
  expect(screen.getByRole("radio", { name: "Light" })).toHaveProperty("checked", true)
  expect(document.documentElement.dataset.preset).toBe("twitter")
  fireEvent.click(screen.getByRole("radio", { name: "Supabase" }))
  fireEvent.click(screen.getByRole("link", { name: "Overview" }))
  expect(document.documentElement.dataset.preset).toBe("supabase")
  fireEvent.click(within(screen.getByRole("navigation", {name: "Main navigation"})).getByRole("link", { name: "Settings" }))
  expect(screen.getByRole("radio", { name: "Supabase" })).toHaveProperty("checked", true)
  mounted.unmount()
  mount()
  expect(screen.getByRole("radio", { name: "Supabase" })).toHaveProperty("checked", true)
  expect(screen.getByRole("radio", { name: "Light" })).toHaveProperty("checked", true)
})

it("keeps the fixed favicon unchanged across every dashboard palette and mode", async () => {
  const html = readFileSync(resolve(process.cwd(), "index.html"), "utf8")
  const icon = new DOMParser().parseFromString(html, "text/html").querySelector<HTMLLinkElement>('link[rel="icon"]')!
  expect(icon.getAttribute("href")).toBe("/src/assets/brand/favicon.svg?no-inline")
  document.head.append(icon)
  const href = icon.getAttribute("href")
  const svgSource = readFileSync(resolve(process.cwd(), "src/assets/brand/favicon.svg"), "utf8")
  const svg = new DOMParser().parseFromString(svgSource, "image/svg+xml")
  expect(svg.querySelector("style")).toBeNull()
  expect(svgSource).not.toMatch(/prefers-color-scheme|currentColor|var\(/)
  expect(svg.querySelector("rect, g, circle, ellipse, polygon")).toBeNull()
  expect([...svg.documentElement.children].map(el => el.localName)).toEqual(["title", "defs", "path", "path"])
  const [j, tick] = svg.querySelectorAll("path")
  expect(j.getAttribute("fill")).toBe("#ffffff")
  expect(j.getAttribute("stroke")).toBe("#30364b")
  expect(tick.getAttribute("fill")).toBe("none")
  expect(tick.getAttribute("stroke")).toBe("url(#match-gradient)")
  expect([...svg.querySelectorAll("stop")].map(stop => stop.getAttribute("stop-color"))).toEqual(["#078ef2", "#8629ee"])
  expect([...svg.querySelectorAll("path")].map(path => path.getAttribute("d"))).toEqual([MONOGRAM, MATCH])
  mount()
  await screen.findByRole("link", { name: "Appearance" })
  for (const name of ["Catppuccin", "Elegant Luxury", "Twitter", "Supabase", "Amber Minimal", "Solar Dusk"]) {
    fireEvent.click(screen.getByRole("radio", { name }))
    for (const mode of ["Light", "Dark"]) {
      fireEvent.click(screen.getByRole("radio", { name: mode }))
      expect(document.querySelector('link[rel="icon"]')).toBe(icon)
      expect(icon.getAttribute("href")).toBe(href)
    }
  }
})
