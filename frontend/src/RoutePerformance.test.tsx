import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"

afterEach(()=>{cleanup();localStorage.clear();vi.unstubAllGlobals()})

it("loads route-specific data only on demand and keeps one live connection across lazy navigation", async()=>{
  const requests:string[]=[]
  let sockets=0
  vi.stubGlobal("WebSocket",class {constructor(){sockets++} close(){}})
  const config={keyword:"stage",location:"Morocco",kind:"internship",days:7,months:0,limit:10,skill:"",sources:["jooble"]}
  vi.stubGlobal("fetch",async(url:string)=>{
    requests.push(url)
    if(url.endsWith("/health"))return Response.json({status:"ready",database:"connected",revision:"0026_discord"})
    if(url.endsWith("/discovery/config"))return Response.json({defaults:config,previous:null,sources:{jooble:"Jooble Morocco"},locations:[],keywords:[],skills:[]})
    if(url.endsWith("/discovery/sources"))return Response.json({jooble:{mode:"active",allowed:true,configured:true,checked:1}})
    if(url.includes("/discovery/jobs?"))return Response.json({items:[],total:0})
    if(url.endsWith("/discovery/presets"))return Response.json([{id:4,name:"Saved search",config}])
    if(url.includes("/discovery/searches?")||url.includes("/api/activity?")) return Response.json([])
    if(url.endsWith("/discovery/stats"))return Response.json({total:0,today:0,strong:0,review:0,relevant:0,recent:[],activity:[],sources:[]})
    if(url.endsWith("/applications/stats"))return Response.json({applied:0})
    if(url.endsWith("/agent"))return Response.json({state:"disabled",history:[],schedules:[],integrations:{}})
    return Response.json({detail:"Locked"},{status:401})
  })
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}})
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/discovery"]}><App/></MemoryRouter></QueryClientProvider>)
  expect(await screen.findByRole("button",{name:"Configure search"})).toBeTruthy()
  expect(sockets).toBe(1)
  expect(requests.some(url=>url.endsWith("/discovery/presets"))).toBe(false)
  expect(requests.some(url=>url.includes("/api/activity?limit=4"))).toBe(false)
  expect(screen.queryByRole("switch",{name:"Jooble Morocco enabled",hidden:true})).toBeNull()
  fireEvent.click(screen.getByRole("button",{name:"Configure search"}))
  expect(await screen.findByRole("option",{name:"Saved search"})).toBeTruthy()
  expect(await screen.findByRole("switch",{name:"Jooble Morocco enabled"})).toBeTruthy()
  fireEvent.change(screen.getByLabelText(/Keywords · one per line/),{target:{value:"Backend Intern"}})
  fireEvent.click(screen.getByRole("button",{name:"Collapse filters"}))
  expect(screen.queryByRole("switch",{name:"Jooble Morocco enabled",hidden:true})).toBeNull()
  expect(screen.getByText("Backend Intern",{selector:".search-config-summary strong"})).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Configure search"}))
  expect(screen.getByLabelText(/Keywords · one per line/)).toHaveProperty("value","Backend Intern")
  fireEvent.click(screen.getByRole("link",{name:"Overview"}))
  await waitFor(()=>expect(requests.some(url=>url.includes("/api/activity?limit=4"))).toBe(true))
  expect(sockets).toBe(1)
  fireEvent.click(within(screen.getByRole("navigation",{name:"Main navigation"})).getByRole("link",{name:"Settings"}))
  expect(await screen.findByRole("link",{name:"Codex CLI"})).toBeTruthy()
  expect(sockets).toBe(1)
})
