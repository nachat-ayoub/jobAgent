import { afterEach, expect, it, vi } from "vitest"
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"

afterEach(() => { cleanup(); localStorage.clear(); delete document.documentElement.dataset.theme; delete document.documentElement.dataset.preset; vi.unstubAllGlobals() })
function mount(ready: boolean) {
  vi.stubGlobal("WebSocket", class {close() {}})
  vi.stubGlobal("fetch", async (url:string) => (url.includes("/profile")) ? Response.json({detail:"Locked"},{status:401}) : Response.json(url.includes("health")
    ? {status:"ready",database:"connected",revision:"0001_workspace"} : [],
    {status:ready ? 200 : 503}))
  const client = new QueryClient({defaultOptions:{queries:{retryDelay:1}}})
  render(<QueryClientProvider client={client}><MemoryRouter><App/></MemoryRouter></QueryClientProvider>)
}
it("shows health and opens the discovery empty state", async () => {
  mount(true)
  expect(await screen.findByText("Backend connected")).toBeTruthy()
  fireEvent.click(screen.getByRole("link",{name:"Internship discovery"}))
  expect(await screen.findByText("Unlock My profile to use discovery →")).toBeTruthy()
})
it("reports backend failure", async () => {
  mount(false)
  expect(await screen.findByText("Backend unavailable")).toBeTruthy()
})


it("persists the Catppuccin light and dark theme and renders shared shadcn controls", async () => {
  localStorage.setItem("theme", "light")
  mount(true)
  const toggle = screen.getByRole("button", {name: "Use dark theme"})
  expect(toggle.getAttribute("data-slot")).toBe("button")
  expect(document.documentElement.dataset.theme).toBe("light")
  fireEvent.click(toggle)
  expect(document.documentElement.dataset.theme).toBe("dark")
  expect(localStorage.getItem("theme")).toBe("dark")
  fireEvent.click(screen.getByRole("button", {name: "Use light theme"}))
  expect(document.documentElement.dataset.theme).toBe("light")
  expect(localStorage.getItem("theme")).toBe("light")
  fireEvent.click(screen.getByRole("link", {name: "My profile"}))
  expect(await screen.findByLabelText("Local access key")).toHaveProperty("tagName", "INPUT")
})

it("prioritizes the opportunity queue and renders a compact summary", async () => {
  mount(true)
  expect(await screen.findByRole("heading", {name:"Overview"})).toBeTruthy()
  const brand = screen.getByRole("link", {name:"JobAgent overview"})
  expect(brand.querySelector(".brand-mark")).toBeTruthy()
  expect(brand.querySelector(".brand-wordmark")).toBeTruthy()
  expect(brand.querySelector(".logo")).toBeNull()
  const action = screen.getByRole("link", {name:"Explore internships"})
  expect(action.getAttribute("data-variant")).toBe("default")
  expect(action.getAttribute("data-slot")).toBe("button")
  expect(action.getAttribute("href")).toBe("/discovery")
  const summary = screen.getByRole("region", {name:"Job search summary"})
  expect(summary.querySelectorAll("a")).toHaveLength(5)
  expect(screen.getByRole("heading", {name:"Recent opportunities"})).toBeTruthy()
  expect(screen.getByRole("heading", {name:"Automation"})).toBeTruthy()
  fireEvent.click(screen.getByRole("button", {name:"Toggle sidebar"}))
  expect(localStorage.getItem("sidebar")).toBe("collapsed")
})


it("shows the installed version and available update in the sidebar and opens the dedicated updater", async () => {
  const current="a".repeat(40),latest="b".repeat(40)
  const calls:string[]=[]
  const status={version:"0.3.10",available:true,current,latest,latest_version:"0.3.11",running:false,last:null,reason:null}
  vi.stubGlobal("WebSocket", class {close() {}})
  vi.stubGlobal("fetch", async (url:string) => {
    calls.push(url)
    if(url.includes("app-update")) return Response.json(status)
    if(url.includes("health")) return Response.json({status:"ready",database:"connected",revision:"0001_workspace"})
    if(url.includes("/profile")) return Response.json({detail:"Locked"},{status:401})
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter><App/></MemoryRouter></QueryClientProvider>)
  const link=await screen.findByRole("link",{name:"JobAgent v0.3.10 · Update available · v0.3.11"})
  expect(link.getAttribute("href")).toBe("/updates")
  expect(link.querySelector(".update-dot")).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Toggle sidebar"}))
  expect(link.getAttribute("title")).toContain("Installed v0.3.10")
  fireEvent.click(link)
  expect(await screen.findByRole("heading",{name:"Updates",level:1})).toBeTruthy()
  expect(await screen.findByRole("button",{name:"Update JobAgent"})).toBeTruthy()
  expect(calls.filter(u=>u.endsWith("app-update/summary"))).toHaveLength(1)
  expect(calls.some(u=>u.endsWith("/install"))).toBe(false)
  fireEvent.click(screen.getByRole("link",{name:"Settings"}))
  await waitFor(()=>expect(screen.queryByRole("heading",{name:"JobAgent updates"})).toBeNull())
})
