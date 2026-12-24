import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { DiscoveryLogs } from "./DiscoveryLogs"

afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.restoreAllMocks()})

const warnings={time:"2026-12-24T03:00:00.000001+00:00",event:"request_retry_queued",source:"alten",run:7,status:"rate_limit"}
const failed={time:"2026-12-24T02:59:00.000001+00:00",event:"request_finished",source:"jobicy",run:6,status:"timeout",duration_ms:51000,rows:0}
const result={time:"2026-12-24T02:58:00.000001+00:00",event:"query_results",source:"alten",run:7,seen:10,added:2,existing:3,filtered:5}
const complete={time:"2026-12-24T02:57:00.000001+00:00",event:"search_finished",source:null,run:7,status:"completed"}
function mount(entries:unknown[]) {
  const urls:string[]=[]
  vi.stubGlobal("fetch", async(url:string)=>{
    urls.push(url)
    const source=new URL(url,"http://127.0.0.1").searchParams.get("source")
    return Response.json({entries:source?entries.filter(entry=>(entry as {source?:string}).source===source):entries,available:true,cap_bytes:50000000})
  })
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
    <MemoryRouter><DiscoveryLogs sources={{alten:"ALTEN",jobicy:"Jobicy"}}/></MemoryRouter>
  </QueryClientProvider>)
  return urls
}
it("shows compact semantic rows, filters only loaded logs, preserves raw metadata, and copies visible filtered data",async()=>{
  const urls=mount([warnings,failed,result,complete])
  expect(urls).toHaveLength(0)
  fireEvent.click(screen.getByRole("button",{name:"View logs"}))
  const panel=await screen.findByRole("region",{name:"Discovery log events"})
  expect(await within(panel).findByText("4 of 4 recent events")).toBeTruthy()
  expect(within(panel).getByText("Retry queued")).toBeTruthy()
  expect(within(panel).getByText("1 error")).toBeTruthy()
  expect(within(panel).getByText("1 warning")).toBeTruthy()
  expect(within(panel).getByText("1 success")).toBeTruthy()
  const time=panel.querySelector("time")!
  expect(time.dateTime).toBe("2026-12-24T03:00:00.000Z")
  expect(time.title).toBe(warnings.time)
  fireEvent.change(within(panel).getByLabelText("Severity"),{target:{value:"error"}})
  expect(within(panel).getByText("1 of 4 recent events")).toBeTruthy()
  expect(within(panel).queryByText("Retry queued")).toBeNull()
  const row=within(panel).getByText("Request finished").closest("details")!
  fireEvent.click(row.querySelector("summary")!)
  expect(row.open).toBe(true)
  expect(row.querySelector("pre")?.textContent).toContain('"duration_ms": 51000')
  const copy=vi.fn().mockResolvedValue(undefined)
  const original=Object.getOwnPropertyDescriptor(navigator,"clipboard")
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:copy}})
  try {
    fireEvent.click(within(panel).getByRole("button",{name:"Copy filtered logs"}))
    await waitFor(()=>expect(copy).toHaveBeenCalledWith(JSON.stringify(failed)))
    fireEvent.change(within(panel).getByLabelText("Severity"),{target:{value:""}})
    fireEvent.change(within(panel).getByPlaceholderText("e.g. rate limit, run #7"),{target:{value:"run #7 rate limit"}})
    expect(within(panel).getByText("1 of 4 recent events")).toBeTruthy()
    fireEvent.click(within(panel).getByRole("button",{name:"Copy filtered logs"}))
    await waitFor(()=>expect(copy).toHaveBeenCalledWith(JSON.stringify(warnings)))
    fireEvent.change(within(panel).getByLabelText("Log source"),{target:{value:"jobicy"}})
    expect(await within(panel).findByText("No matching events")).toBeTruthy()
    expect(urls.at(-1)).toContain("source=jobicy")
    fireEvent.click(within(panel).getByRole("button",{name:"Reset filters"}))
    expect(await within(panel).findByText("4 of 4 recent events")).toBeTruthy()
  } finally {
    if(original) Object.defineProperty(navigator,"clipboard",original)
    else Reflect.deleteProperty(navigator,"clipboard")
  }
  fireEvent.click(screen.getByRole("button",{name:"Hide logs"}))
  expect(screen.queryByRole("region",{name:"Discovery log events"})).toBeNull()
})
it("paginates a bounded loaded event list without losing exact metadata",async()=>{
  mount(Array.from({length:29},(_,i)=>({...result,time:new Date(2026,11,24,0,i).toISOString(),run:i+1})))
  fireEvent.click(screen.getByRole("button",{name:"View logs"}))
  const panel=await screen.findByRole("region",{name:"Discovery log events"})
  expect(await within(panel).findByText("29 of 29 recent events")).toBeTruthy()
  expect(panel.querySelectorAll("details")).toHaveLength(25)
  fireEvent.click(within(panel).getByRole("button",{name:"Next"}))
  expect(panel.querySelectorAll("details")).toHaveLength(4)
  expect(within(panel).getByText("Page 2 of 2")).toBeTruthy()
  fireEvent.click(within(panel).getByRole("button",{name:"Previous"}))
  expect(panel.querySelectorAll("details")).toHaveLength(25)
})
