import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "./App"
import { CodexSetup } from "@/components/CodexSetup"

const version = "0.179.0"
const command = 'cd "$HOME"\nexport CODEX_HOME="$HOME/.jobagent-codex"\ncodex login'
const missing = { connection:"missing", installed_version:null, supported_version:version,
  node_version:"24.15.0", npm_version:"11.12.1", requires_node:false, custom_override:false,
  managed_exists:false, can_install:true, installing:false, elapsed_seconds:0 }
afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

function mount(component = <App/>) {
  vi.stubGlobal("WebSocket", class { close() {} })
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}})
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/settings"]}>{component}</MemoryRouter></QueryClientProvider>)
}

it("detects missing CLI, checks stable versions only on request, confirms pinned install, polls progress and gives the sign-in command", async () => {
  const requests: [string, unknown][] = []
  let progressReads = 0
  let installed = false
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    requests.push([url, opts.method === "POST" ? JSON.parse(String(opts.body)) : null])
    if (url.endsWith("/codex/install")) {
      installed = true
      return Response.json({installing:true,stage:"Preparing installation",elapsed_seconds:0}, {status:202})
    }
    if (url.endsWith("/codex/updates")) return Response.json({latest_version:"0.180.0",supported_version:version,newer_release:true})
    if (url.endsWith("/codex/setup")) return Response.json(!installed ? missing :
      ++progressReads < 2 ? {connection:"busy",supported_version:version,can_install:false,installing:true,
        stage:"Downloading the supported npm package",elapsed_seconds:3} :
        {...missing,connection:"login_required",installed_version:version,managed_exists:true,can_install:false,
          stage:"Installation complete",elapsed_seconds:5,login_command:command})
    if (url.includes("/api/health")) return Response.json({status:"ready",database:"connected"})
    if (url.endsWith("/agent")) return Response.json({provider:"template",model:"None",connection:"Ready",busy:false})
    return Response.json({detail:"Locked"},{status:401})
  })
  const clipboard = vi.fn().mockResolvedValue(undefined)
  const original = Object.getOwnPropertyDescriptor(navigator,"clipboard")
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:clipboard}})
  try {
    mount()
    expect(await screen.findByText("CLI not found", {}, {timeout:5000})).toBeTruthy()
    expect(screen.getByRole("link",{name:"Codex CLI"})).toHaveProperty("hash","#settings-codex")
    expect(requests.some(([url]) => url.endsWith("/codex/updates"))).toBe(false)
    fireEvent.click(screen.getByRole("button",{name:"Check for updates"}))
    expect(await screen.findByText(/Updating to it is blocked/)).toBeTruthy()
    fireEvent.click(screen.getByRole("button",{name:"Install Codex CLI"}))
    const confirmation = screen.getByRole("group",{name:"Confirm Codex CLI installation"})
    expect(requests.some(([url]) => url.endsWith("/codex/install"))).toBe(false)
    fireEvent.click(within(confirmation).getByRole("button",{name:"Cancel"}))
    expect(screen.queryByRole("group",{name:"Confirm Codex CLI installation"})).toBeNull()
    fireEvent.click(screen.getByRole("button",{name:"Install Codex CLI"}))
    fireEvent.click(screen.getByRole("button",{name:`Confirm install ${version}`}))
    expect(await screen.findByRole("progressbar",{name:"Codex CLI installation progress"})).toBeTruthy()
    expect(await screen.findByText(/does not expose reliable remaining time/)).toBeTruthy()
    expect(await screen.findByText("ChatGPT sign-in needed",{}, {timeout:5000})).toBeTruthy()
    expect(screen.getByLabelText("Codex terminal sign-in command")).toHaveProperty("value",command)
    fireEvent.click(screen.getByRole("button",{name:"Copy sign-in command"}))
    await waitFor(() => expect(clipboard).toHaveBeenCalledWith(command))
    expect(requests.filter(([url]) => url.endsWith("/codex/install"))).toEqual([[expect.any(String),{confirm:true,version}]])
  } finally {
    if(original) Object.defineProperty(navigator,"clipboard",original)
    else Reflect.deleteProperty(navigator,"clipboard")
  }
})

it("shows a disabled install action and copyable dependency guidance when Node/npm are absent", async () => {
  vi.stubGlobal("fetch",async () => Response.json({...missing,node_version:null,npm_version:null,requires_node:true,can_install:false}))
  mount(<CodexSetup/>)
  expect(await screen.findByText(/Install Node.js 24 or later/)).toBeTruthy()
  expect((screen.getByRole("button",{name:"Install Codex CLI"}) as HTMLButtonElement).disabled).toBe(true)
  expect(screen.getByRole("button",{name:"Copy service PATH command"})).toBeTruthy()
  expect(screen.getByLabelText("restart JobAgent")).toHaveProperty("value","./jobagent restart")
})

it("keeps an unsupported custom binary untouched and explains that newer release is blocked", async () => {
  vi.stubGlobal("fetch",async () => Response.json({...missing,connection:"unsupported",installed_version:"0.180.0",custom_override:true,can_install:false}))
  mount(<CodexSetup/>)
  expect((await screen.findByText("JOBAGENT_CODEX_BIN")).closest("p")?.textContent).toContain("JobAgent preserves it")
  expect((screen.getByRole("button",{name:`Update JobAgent CLI to ${version}`}) as HTMLButtonElement).disabled).toBe(true)
  expect(screen.getByRole("button",{name:"Copy edit custom binary setting"})).toBeTruthy()
})

it("requires unlocked profile access", async () => {
  vi.stubGlobal("fetch",async () => Response.json({detail:"Locked"},{status:401}))
  mount(<CodexSetup/>)
  expect(await screen.findByRole("link",{name:"Unlock My profile to configure Codex CLI."})).toHaveProperty("pathname","/profile")
  expect(screen.queryByRole("button",{name:"Install Codex CLI"})).toBeNull()
})

it("explicit refresh bypasses local setup inventory caches", async () => {
  const calls: string[] = []
  vi.stubGlobal("fetch", async (url: string) => {
    calls.push(url)
    return Response.json(missing)
  })
  mount(<CodexSetup/>)
  await screen.findByText("CLI not found")
  fireEvent.click(screen.getByRole("button", {name:"Refresh status"}))
  await waitFor(() => expect(calls.some(url => url.endsWith("/codex/setup?refresh=true"))).toBe(true))
  expect(calls.filter(url => url.endsWith("/codex/setup"))).toHaveLength(1)
})

it("reproduces the old CLI / Node 20 screenshot with clear supported-update instructions", async () => {
  const posts: unknown[] = []
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit) => {
    if(opts.method==="POST") posts.push(opts.body)
    if(url.endsWith("/codex/updates")) return Response.json({latest_version:"0.180.0",supported_version:version,newer_release:true})
    return Response.json({...missing,connection:"unsupported",installed_version:"0.173.0",node_version:"20.20.2",npm_version:"10.8.2",
      requires_node:true,can_install:false,install_blocker:"node"})
  })
  const original=Object.getOwnPropertyDescriptor(navigator,"clipboard")
  const clipboard=vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:clipboard}})
  try {
    mount(<CodexSetup/>)
    const update=await screen.findByRole("button",{name:`Update JobAgent CLI to ${version}`})
    expect((update as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText(/JobAgent sees Node 20.20.2/)).toBeTruthy()
    expect(screen.getByLabelText("terminal version check")).toHaveProperty("value",expect.stringContaining("node --version"))
    expect(screen.getByLabelText("Node 24 commands")).toHaveProperty("value",expect.stringContaining("nvm install 24"))
    expect(screen.getByLabelText("service PATH command")).toHaveProperty("value",expect.stringContaining("export PATH=%q:%q:"))
    fireEvent.click(screen.getByRole("button",{name:"Copy service PATH command"}))
    await waitFor(()=>expect(clipboard).toHaveBeenCalledWith(expect.stringContaining("command -v node")))
    expect(screen.getByRole("link",{name:"official Node.js Linux installation instructions"})).toHaveProperty("href","https://nodejs.org/en/download")
    fireEvent.click(screen.getByRole("button",{name:"Check for updates"}))
    expect(await screen.findByText(/Latest stable registry release: 0.180.0/)).toBeTruthy()
    expect(screen.getByText(/supported update above remains the only installable release/)).toBeTruthy()
    expect(posts).toEqual([])
  } finally {
    if(original)Object.defineProperty(navigator,"clipboard",original)
    else Reflect.deleteProperty(navigator,"clipboard")
  }
})

it("updates the supported isolated version only after owner confirmation when Node is ready",async()=>{
  const posts:unknown[]=[]
  let ready=false
  vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
    if(url.endsWith("/codex/install")){
      posts.push(JSON.parse(String(opts.body)));ready=true
      return Response.json({installing:true},{status:202})
    }
    return Response.json(ready?{...missing,connection:"login_required",installed_version:version,can_install:false}:
      {...missing,connection:"unsupported",installed_version:"0.173.0",install_blocker:null})
  })
  mount(<CodexSetup/>)
  const button=await screen.findByRole("button",{name:`Update JobAgent CLI to ${version}`})
  expect((button as HTMLButtonElement).disabled).toBe(false)
  fireEvent.click(button)
  const confirm=screen.getByRole("group",{name:"Confirm Codex CLI installation"})
  expect(posts).toEqual([])
  fireEvent.click(within(confirm).getByRole("button",{name:`Confirm update ${version}`}))
  await waitFor(()=>expect(posts).toEqual([{confirm:true,version}]))
})
