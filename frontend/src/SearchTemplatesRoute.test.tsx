import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"
import { sourceSelectionKey } from "@/lib/source-selection"

afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals() })

it("applies templates only on explicit request, preserves source/filter settings and submits focused unique queries", async () => {
  const defaults = { keyword:"Custom keyword",location:"Rabat",kind:"internship",days:7,months:0,minimum_months:5,
    allow_unknown_duration:false,skill:"TypeScript",limit:15,sources:["alten"] }
  const posts: [string, Record<string, unknown>][] = []
  localStorage.setItem(sourceSelectionKey, '["alten"]')
  vi.stubGlobal("WebSocket", class { close() {} })
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") { posts.push([url, JSON.parse(String(options.body))]); return Response.json({id:1,created:true}) }
    return Response.json(url.includes("/api/health") ? {status:"ready",database:"connected"}
      : url.endsWith("/config") ? {defaults,previous:null,keywords:[],locations:[],skills:["TypeScript"],sources:{alten:"ALTEN",jobicy:"Jobicy"}}
      : url.endsWith("/sources") ? {alten:{mode:"active"},jobicy:{mode:"active"}}
      : url.endsWith("/presets") ? [{id:8,name:"My saved search",config:defaults}]
      : url.includes("/jobs?") ? {items:[],total:0} : [])
  })
  const client = new QueryClient({ defaultOptions:{queries:{retry:false}} })
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/discovery"]}><App/></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByRole("button",{name:"Configure search"}))
  const keywords = screen.getByLabelText(/Keywords · one per line/)
  const locations = screen.getByLabelText(/Locations · one per line/)
  expect(keywords).toHaveProperty("value","Custom keyword")
  expect(locations).toHaveProperty("value","Rabat")
  expect(posts).toEqual([])
  fireEvent.click(screen.getByRole("button",{name:"Apply Backend internship, Morocco"}))
  expect(keywords).toHaveProperty("value","Stage développeur backend\nBackend Developer Intern")
  expect(locations).toHaveProperty("value","Morocco")
  expect(screen.getByLabelText("Minimum internship duration (months, 0 for any)")).toHaveProperty("value","5")
  expect(screen.getByLabelText("Duration in months (0 for any)")).toHaveProperty("value","0")
  expect(screen.getByLabelText(/Required skill/)).toHaveProperty("value","TypeScript")
  expect(screen.getByLabelText("Match limit per query and source")).toHaveProperty("value","15")
  expect(screen.getByLabelText("Include unknown or conflicting duration for eligibility review")).toHaveProperty("checked",false)
  expect(localStorage.getItem(sourceSelectionKey)).toBe('["alten"]')
  expect(posts).toEqual([])
  expect(await screen.findByText("My saved search")).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"30 days"}))
  expect(screen.getByLabelText("Maximum age in days (0 for any)")).toHaveProperty("value","30")
  fireEvent.click(screen.getByRole("button",{name:"7 days"}))
  expect(screen.getByLabelText("Maximum age in days (0 for any)")).toHaveProperty("value","7")
  fireEvent.click(screen.getByRole("button",{name:"Apply Remote junior software roles, Worldwide remote"}))
  expect(screen.getByLabelText("Contract")).toHaveProperty("value","junior_fulltime")
  expect(screen.queryByLabelText("Minimum internship duration (months, 0 for any)")).toBeNull()
  expect(screen.queryByLabelText("Duration in months (0 for any)")).toBeNull()
  expect(locations).toHaveProperty("value","Worldwide remote")
  expect(posts).toEqual([])
  fireEvent.click(screen.getByRole("button",{name:"Apply Remote technology internship, Worldwide remote"}))
  expect(screen.getByLabelText("Contract")).toHaveProperty("value","internship")
  expect(screen.getByLabelText("Minimum internship duration (months, 0 for any)")).toHaveProperty("value","5")
  fireEvent.change(keywords,{target:{value:"Stage développeur backend\nSTAGE DEVELOPPEUR  BACKEND\nBackend Developer Intern"}})
  fireEvent.change(locations,{target:{value:"Worldwide remote\nWORLDWIDE REMOTE"}})
  expect(screen.getByText("2 repeated keyword or location lines are counted once.")).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Search now"}))
  await waitFor(() => expect(posts).toHaveLength(1))
  expect(posts[0][0]).toContain("/discovery/searches")
  expect(posts[0][1]).toMatchObject({keywords:["Stage développeur backend","Backend Developer Intern"],locations:["Worldwide remote"],
    sources:["alten"],kind:"internship",days:7,minimum_months:5,months:0,allow_unknown_duration:false,limit:15,skill:"TypeScript"})
})
