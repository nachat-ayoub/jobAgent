import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"

class MockSocket {
  static sockets: MockSocket[] = []
  onmessage?: (event:{data:string}) => void
  onclose?: () => void
  constructor(readonly url:string) {MockSocket.sockets.push(this)}
  close() {this.onclose?.()}
  message(value:unknown) {this.onmessage?.({data:JSON.stringify(value)})}
}

afterEach(()=>{
  cleanup()
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  MockSocket.sockets=[]
})

it("refreshes mounted dashboard data and only shows new committed meaningful outcomes", async () => {
  vi.stubGlobal("WebSocket",MockSocket)
  let total=1
  const fetches:string[]=[]
  vi.stubGlobal("fetch",async (url:string)=>{
    fetches.push(url)
    if (url.endsWith("/health")) return Response.json({status:"ready",database:"connected",revision:"0026_discord"})
    if (url.endsWith("/discovery/stats")) return Response.json({total,today:0,strong:0,review:0,relevant:0,sources:[],recent:[],activity:[]})
    if (url.endsWith("/applications/stats")) return Response.json({applied:0})
    if (url.endsWith("/agent")) return Response.json({state:"disabled",history:[],schedules:[],integrations:{}})
    return Response.json([])
  })
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}})
  const mounted=render(<QueryClientProvider client={client}><MemoryRouter><App/></MemoryRouter></QueryClientProvider>)
  const discoveries=screen.getByRole("link",{name:/Discoveries/})
  await waitFor(()=>expect(discoveries.textContent).toContain("1"))
  expect(MockSocket.sockets).toHaveLength(1)
  const first=MockSocket.sockets[0]
  act(()=>first.message({type:"activity",latest:5}))
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  const before=fetches.filter(u=>u.endsWith("/discovery/stats")).length
  act(()=>first.message({type:"activity",latest:6,events:[]}))
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  expect(fetches.filter(u=>u.endsWith("/discovery/stats"))).toHaveLength(before)
  total=9
  act(()=>first.message({type:"activity",latest:7,events:[{id:7,code:"discovery.completed"}]}))
  await waitFor(()=>expect(discoveries.textContent).toContain("9"))
  const panel=await screen.findByRole("region",{name:"Workspace notifications"})
  expect(within(panel).getByText("Search completed")).toBeTruthy()
  act(()=>first.message({type:"activity",latest:7,events:[{id:7,code:"discovery.completed"}]}))
  expect(within(panel).getAllByText("Search completed")).toHaveLength(1)
  fireEvent.click(within(panel).getByRole("button",{name:"Dismiss Search completed"}))
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  act(()=>first.message({type:"activity",latest:8,events:[{id:8,code:"agent.gmail.completed"}]}))
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  act(()=>first.message({type:"activity",latest:9,events:[{id:9,code:"agent.gmail.failed"}]}))
  expect(await screen.findByText("Gmail synchronization failed")).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Dismiss Gmail synchronization failed"}))
  vi.useFakeTimers()
  act(()=>first.close())
  await act(async()=>{await vi.advanceTimersByTimeAsync(10_000)})
  expect(MockSocket.sockets).toHaveLength(2)
  const second=MockSocket.sockets[1]
  act(()=>second.message({type:"activity",latest:11,events:[{id:11,code:"discovery.failed"}]}))
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  act(()=>second.message({type:"activity",latest:13,events:[{id:12,code:"discovery.completed"},{id:13,code:"agent.workflow.completed"}]}))
  expect(screen.getByText("Workflow completed")).toBeTruthy()
  expect(screen.queryByText("Search completed")).toBeNull()
  await act(async()=>{await vi.advanceTimersByTimeAsync(10_000)})
  expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
  mounted.unmount()
  client.clear()
})

it("opens and focuses the latest report from a search notification even from older history on Discovery", async () => {
  vi.stubGlobal("WebSocket",MockSocket)
  const config = {keyword:"stage",location:"Morocco",kind:"internship",days:7,months:0,skill:"",limit:5,sources:["alten"]}
  const runs = Array.from({length:10}, (_,i)=>({id:20-i,started:new Date(Date.now()-120000*(i+1)).toISOString(),status:"partial",config,current:null,reports:[]}))
  const older = [{...runs[0],id:10,status:"completed"}]
  const scroll = vi.fn()
  const originalScroll = Object.getOwnPropertyDescriptor(HTMLElement.prototype,"scrollIntoView")
  Object.defineProperty(HTMLElement.prototype,"scrollIntoView",{configurable:true,value:scroll})
  vi.stubGlobal("fetch", async (url:string) => Response.json(
    url.endsWith("/health") ? {status:"ready",database:"connected"}
      : url.endsWith("/config") ? {defaults:config,previous:null,keywords:[],locations:[],skills:[],sources:{alten:"ALTEN"}}
      : url.includes("/searches?page=1") ? runs
      : url.includes("/searches?page=2") ? older
      : url.includes("/jobs?") ? {items:[],total:0}
      : url.endsWith("/sources") ? {} : []
  ))
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}})
  try {
    render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/discovery"]}><App/></MemoryRouter></QueryClientProvider>)
    await screen.findByText("Latest")
    fireEvent.click(screen.getByRole("button",{name:"Older searches"}))
    await waitFor(()=>expect(screen.queryByText("Latest")).toBeNull())
    const socket = MockSocket.sockets[0]
    act(()=>socket.message({type:"activity",latest:1}))
    act(()=>socket.message({type:"activity",latest:2,events:[{id:2,code:"discovery.partial"}]}))
    const link = await screen.findByRole("link",{name:"View latest search report"})
    expect(link.getAttribute("href")).toBe("/discovery#search-history")
    fireEvent.click(link)
    await waitFor(()=>{
      const panel = document.getElementById("search-history")!
      expect(document.activeElement).toBe(panel)
      expect(panel.querySelector("details.run-disclosure")?.hasAttribute("open")).toBe(true)
      expect(within(panel).getByText("Latest")).toBeTruthy()
      expect(scroll).toHaveBeenCalled()
    })
    expect(screen.queryByRole("region",{name:"Workspace notifications"})).toBeNull()
    const panel = document.getElementById("search-history")!
    panel.querySelector("details.run-disclosure")!.removeAttribute("open")
    fireEvent.click(screen.getByRole("button",{name:"Older searches"}))
    act(()=>socket.message({type:"activity",latest:3,events:[{id:3,code:"discovery.failed"}]}))
    fireEvent.click(await screen.findByRole("link",{name:"View latest search report"}))
    await waitFor(()=>expect(panel.querySelector("details.run-disclosure")?.hasAttribute("open")).toBe(true))
    expect(scroll).toHaveBeenCalledTimes(2)
  } finally {
    client.clear()
    if (originalScroll) Object.defineProperty(HTMLElement.prototype,"scrollIntoView",originalScroll)
    else Reflect.deleteProperty(HTMLElement.prototype,"scrollIntoView")
  }
})
