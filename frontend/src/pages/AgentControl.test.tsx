import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { afterEach, expect, it, vi } from "vitest"
import { AgentControl } from "./AgentControl"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it("allows a dry preview before enabling automation and shows the persisted run", async()=>{
  const writes:{url:string;body:unknown}[]=[]
  vi.stubGlobal("fetch", async(url:string,init:RequestInit)=>{
    if(init.method==="POST"){
      writes.push({url,body:JSON.parse(String(init.body))})
      return Response.json({id:1})
    }
    return Response.json({
      state:"disabled",policy:{mode:"manual",timezone:"Africa/Casablanca",language:"en",
        template:"engineeringresumes",intervals:{analysis:120},enabled_tasks:["analysis"],presets:[],
        minimum_score:75,max_age:30,analysis_limit:5,daily_packages:1},
      review:{mail:0,calendar:0}, suggestions:[], totals:{discovered:0,prepared:0,analyzed:0},integrations:{gmail:"Disconnected"},pending:0,
      presets:[],schedules:[{task:"analysis",due:null,success:null,retries:0}],
      history:writes.length?[{id:1,task:"workflow",status:"completed",step:"Finished",detail:"Preview",dry:true,started:1,counts:{planned_analyses:2}}]:[],
    })
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AgentControl/></MemoryRouter></QueryClientProvider>)
  expect((await screen.findByRole("button",{name:"Run now"}) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(screen.getByRole("button",{name:"Preview dry run"}))
  await waitFor(()=>expect(writes).toEqual([{url:"/api/profile/agent/run",body:{task:"workflow",dry:true}}]))
  expect(await screen.findByText("planned analyses 2")).toBeTruthy()
})

it("keeps grouped settings editable and saves the whole policy once", async()=>{
  const policy={mode:"assisted",timezone:"Africa/Casablanca",language:"en",template:"engineeringresumes",
    intervals:{discovery:120,analysis:120,calendar:60},enabled_tasks:["analysis"],presets:[1],
    minimum_score:75,max_age:30,analysis_limit:5,daily_packages:1}
  const writes:unknown[]=[]
  vi.stubGlobal("fetch",async(url:string,init:RequestInit)=>{
    if(init.method==="POST"){
      const body=JSON.parse(String(init.body))
      writes.push({url,body})
      Object.assign(policy,body)
      return Response.json({})
    }
    return Response.json({
      state:"enabled",policy,review:{mail:0,calendar:0},suggestions:[],totals:{discovered:0,prepared:0,analyzed:0},
      integrations:{gmail:"Disconnected"},pending:0,presets:[{id:1,name:"Morocco"},{id:2,name:"Remote"}],
      schedules:["discovery","analysis","calendar"].map(task=>({task,due:null,success:null,retries:0})),history:[],
    })
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AgentControl inference={<p>CV generation</p>}/></MemoryRouter></QueryClientProvider>)
  const general=within(await screen.findByRole("region",{name:"General settings"}))
  const saved=within(screen.getByRole("region",{name:"Saved searches"}))
  const schedules=within(screen.getByRole("region",{name:"Schedules"}))
  const submit=screen.getByRole("button",{name:"Save automation settings"}) as HTMLButtonElement
  expect(submit.disabled).toBe(true)
  fireEvent.change(general.getByLabelText("Minimum match score"),{target:{value:"85"}})
  fireEvent.click(saved.getByRole("checkbox",{name:"Remote"}))
  fireEvent.click(schedules.getByRole("checkbox",{name:"Calendar synchronization"}))
  fireEvent.change(schedules.getByRole("spinbutton",{name:"Interval in minutes · Calendar synchronization"}),{target:{value:"90"}})
  expect(screen.getByText("Unsaved settings")).toBeTruthy()
  expect((screen.getByRole("button",{name:"Run now"}) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.click(submit)
  await waitFor(()=>expect(writes).toEqual([{url:"/api/profile/agent/policy",body:{
    ...policy,minimum_score:85,presets:[1,2],intervals:{discovery:120,analysis:120,calendar:90},enabled_tasks:["analysis","calendar"],
  }}]))
  expect(await screen.findByText("Settings are up to date.")).toBeTruthy()
  expect(screen.getByRole("heading",{name:"Execution history"})).toBeTruthy()
  expect(screen.getByText("CV generation")).toBeTruthy()
})

it("guides blocked task actions and falls back to a valid task after saving", async()=>{
  const policy={mode:"manual",timezone:"Africa/Casablanca",language:"en",template:"engineeringresumes",
    intervals:{analysis:120,calendar:60},enabled_tasks:["analysis","calendar"],presets:[],
    minimum_score:75,max_age:30,analysis_limit:5,daily_packages:1}
  const calls:{url:string;body:unknown}[]=[]
  let state="paused"
  vi.stubGlobal("fetch",async(url:string,init:RequestInit)=>{
    if(init.method==="POST"){
      const body=JSON.parse(String(init.body))
      calls.push({url,body})
      if(url.endsWith("/policy"))Object.assign(policy,body)
      if(url.endsWith("/resume"))state="enabled"
      return Response.json({})
    }
    return Response.json({state,policy,review:{mail:0,calendar:0},suggestions:[],totals:{discovered:0,prepared:0,analyzed:0},
      integrations:{},pending:0,presets:[],schedules:["analysis","calendar"].map(task=>({task,due:null,success:null,retries:0})),history:[]})
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AgentControl/></MemoryRouter></QueryClientProvider>)
  const run=await screen.findByRole("button",{name:"Run now"}) as HTMLButtonElement
  const preview=screen.getByRole("button",{name:"Preview dry run"}) as HTMLButtonElement
  expect(run.disabled&&preview.disabled).toBe(true)
  expect(screen.getByText(/Resume the agent under Agent state/)).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Resume"}))
  await waitFor(()=>expect(run.disabled).toBe(false))
  const task=screen.getByLabelText("Task to run") as HTMLSelectElement
  fireEvent.change(task,{target:{value:"calendar"}})
  const calendar=within(screen.getByRole("region",{name:"Schedules"})).getByRole("checkbox",{name:"Calendar synchronization"})
  fireEvent.click(calendar)
  expect(run.disabled&&preview.disabled).toBe(true)
  expect(screen.getByText(/Save or discard unsaved automation settings/)).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Discard unsaved changes"}))
  expect(run.disabled).toBe(false)
  expect(task.value).toBe("calendar")
  expect(calls).toHaveLength(1)
  fireEvent.click(calendar)
  fireEvent.click(screen.getByRole("button",{name:"Save automation settings"}))
  await waitFor(()=>expect(task.value).toBe("workflow"))
  await waitFor(()=>expect(run.disabled).toBe(false))
  fireEvent.click(preview)
  await waitFor(()=>expect(calls.at(-1)).toEqual({url:"/api/profile/agent/run",body:{task:"workflow",dry:true}}))
})

it("distinguishes a service failure from a locked profile and offers retry", async()=>{
  let status=503
  vi.stubGlobal("fetch",async()=>Response.json({detail:"Unavailable"},{status}))
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AgentControl/></MemoryRouter></QueryClientProvider>)
  expect(await screen.findByText(/Could not load automation status/)).toBeTruthy()
  expect(screen.queryByRole("link",{name:"Unlock My profile"})).toBeNull()
  status=401
  fireEvent.click(screen.getByRole("button",{name:"Retry loading automation"}))
  expect(await screen.findByRole("link",{name:"Unlock My profile"})).toBeTruthy()
})
