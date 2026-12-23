import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"
import { CodexSetup } from "@/components/CodexSetup"

const supported="0.179.0", latest="0.180.0"
const initial={connection:"missing",installed_version:null,supported_version:supported,can_update_existing:false,
  update_blocker:"not_npm",installing:false,elapsed_seconds:0,node_version:"20.20.2",npm_version:"10.8.2"}
afterEach(()=>{cleanup();localStorage.clear();vi.unstubAllGlobals();vi.restoreAllMocks()})
function mount(component=<CodexSetup/>){
  vi.stubGlobal("WebSocket",class {close(){}})
  return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
    <MemoryRouter initialEntries={["/settings"]}>{component}</MemoryRouter></QueryClientProvider>)
}
it("missing CLI shows official install commands, not a hidden second installation",async()=>{
  const calls:string[]=[]
  vi.stubGlobal("fetch",async(url:string)=>{
    calls.push(url)
    if(url.endsWith("/codex/updates"))return Response.json({latest_version:latest,supported_version:supported,newer_release:true})
    if(url.includes("/codex/setup"))return Response.json(initial)
    if(url.includes("/api/health"))return Response.json({status:"ready",database:"connected"})
    if(url.endsWith("/agent"))return Response.json({provider:"template",model:"None",connection:"Ready",busy:false})
    return Response.json({detail:"Locked"},{status:401})
  })
  mount(<App/>)
  expect(await screen.findByText("CLI not found",{}, {timeout:5000})).toBeTruthy()
  expect(screen.getByRole("link",{name:"Codex CLI"})).toHaveProperty("hash","#settings-codex")
  expect(screen.getByLabelText("npm update command")).toHaveProperty("value",expect.stringContaining("npm install -g @openai/codex@latest"))
  expect(screen.getByLabelText("standalone installer command")).toHaveProperty("value",expect.stringContaining("https://chatgpt.com/codex/install.sh"))
  expect(calls.some(url=>url.endsWith("/codex/updates"))).toBe(false)
  fireEvent.click(screen.getByRole("button",{name:"Check for Codex CLI updates"}))
  expect(await screen.findByText(latest,{exact:true})).toBeTruthy()
  expect(calls.some(url=>url.endsWith("/codex/install"))).toBe(false)
})
it("old system CLI with Node20 has actionable terminal instructions",async()=>{
  vi.stubGlobal("fetch",async(url:string)=>Response.json(url.endsWith("/codex/updates")?
    {latest_version:latest,supported_version:supported,newer_release:true}:
    {...initial,connection:"unsupported",installed_version:"0.173.0",cli_path:"/usr/bin/codex"}))
  mount()
  expect(await screen.findByText("0.173.0",{exact:true})).toBeTruthy()
  expect(screen.getByLabelText("compatible npm command")).toHaveProperty("value",expect.stringContaining("@openai/codex@0.179.0"))
  expect(screen.getByLabelText("npm update command")).toHaveProperty("value",expect.stringContaining("@openai/codex@latest"))
  expect(screen.getByText(/Node 16\+ are needed/)).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Check for Codex CLI updates"}))
  expect(await screen.findByText(/0.180.0 is available/)).toBeTruthy()
  expect(screen.queryByRole("button",{name:"Update Codex CLI to 0.180.0"})).toBeNull()
  expect(screen.getByRole("button",{name:"Copy npm update command"})).toBeTruthy()
  expect(screen.queryByText(/Update JobAgent CLI/)).toBeNull()
})
it("updates the actual verified npm CLI to latest only with explicit confirmation",async()=>{
  let state="before", reads=0
  const posts:unknown[]=[]
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
    if(url.endsWith("/codex/updates"))return Response.json({latest_version:latest,supported_version:supported,newer_release:true})
    if(opts.method==="POST"){
      posts.push([url,JSON.parse(String(opts.body))]);state="updating";return Response.json({installing:true},{status:202})
    }
    if(state==="updating" && ++reads<2)return Response.json({...initial,connection:"busy",installing:true,stage:"Updating your existing Codex CLI"})
    return Response.json({...initial,connection:"unsupported",installed_version:state==="before"?"0.173.0":latest,
      can_update_existing:true,update_blocker:null,cli_path:"/home/user/npm/bin/codex"})
  })
  mount()
  await screen.findByText("0.173.0",{exact:true})
  fireEvent.click(screen.getByRole("button",{name:"Check for Codex CLI updates"}))
  fireEvent.click(await screen.findByRole("button",{name:"Update Codex CLI to 0.180.0"}))
  const confirm=screen.getByRole("group",{name:"Confirm Codex CLI update"})
  expect(posts).toEqual([])
  expect(confirm.textContent).toContain("not yet validated")
  fireEvent.click(within(confirm).getByRole("button",{name:"Cancel"}))
  expect(posts).toEqual([])
  fireEvent.click(screen.getByRole("button",{name:"Update Codex CLI to 0.180.0"}))
  fireEvent.click(screen.getByRole("button",{name:"Confirm update 0.180.0"}))
  expect(await screen.findByRole("progressbar",{name:"Codex CLI update progress"})).toBeTruthy()
  expect(await screen.findByText("Your Codex CLI is up to date with the stable release.",{}, {timeout:5000})).toBeTruthy()
  expect(posts).toEqual([["/api/profile/discovery/agent/codex/update",{confirm:true,version:latest}]])
})
it("offers compatible update separately and keeps dedicated login distinct from the binary",async()=>{
  let ready=false
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
    if(opts.method==="POST"){expect(url.endsWith("/codex/update")).toBe(true);expect(JSON.parse(String(opts.body))).toEqual({confirm:true,version:supported});ready=true;return Response.json({installing:true},{status:202})}
    return Response.json({...initial,connection:ready?"login_required":"unsupported",installed_version:ready?supported:"0.173.0",can_update_existing:true,update_blocker:null,login_command:ready?"codex login":null})
  })
  mount()
  fireEvent.click(await screen.findByRole("button",{name:`Update Codex CLI to ${supported} (CV compatible)`}))
  fireEvent.click(screen.getByRole("button",{name:`Confirm update ${supported}`}))
  expect(await screen.findByLabelText("sign-in command")).toHaveProperty("value","codex login")
  expect(screen.getByText(/same installed Codex CLI/)).toBeTruthy()
})
it("requires unlocked profile access",async()=>{
  vi.stubGlobal("fetch",async()=>Response.json({detail:"Locked"},{status:401}))
  mount()
  expect(await screen.findByRole("link",{name:"Unlock My profile to configure Codex CLI."})).toHaveProperty("pathname","/profile")
})
it("explicit refresh bypasses local setup inventory caches",async()=>{
  const calls:string[]=[]
  vi.stubGlobal("fetch",async(url:string)=>{calls.push(url);return Response.json(initial)})
  mount()
  await screen.findByText("CLI not found")
  fireEvent.click(screen.getByRole("button",{name:"Refresh status"}))
  await waitFor(()=>expect(calls.some(url=>url.endsWith("/codex/setup?refresh=true"))).toBe(true))
  expect(calls.filter(url=>url.endsWith("/codex/setup"))).toHaveLength(1)
})
