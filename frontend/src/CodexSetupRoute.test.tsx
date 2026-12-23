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
    expect(await screen.findByText("CLI not found")).toBeTruthy()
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

it("shows local dependency guidance and does not offer installation if Node/npm are absent", async () => {
  vi.stubGlobal("fetch",async () => Response.json({...missing,node_version:null,npm_version:null,requires_node:true,can_install:false}))
  mount(<CodexSetup/>)
  expect(await screen.findByText(/Install Node.js 24 or later/)).toBeTruthy()
  expect(screen.queryByRole("button",{name:"Install Codex CLI"})).toBeNull()
})

it("keeps an unsupported custom binary untouched and explains that newer release is blocked", async () => {
  vi.stubGlobal("fetch",async () => Response.json({...missing,connection:"unsupported",installed_version:"0.180.0",custom_override:true,can_install:false}))
  mount(<CodexSetup/>)
  expect((await screen.findByText("JOBAGENT_CODEX_BIN")).closest("p")?.textContent).toContain("JobAgent preserves it")
  expect(screen.queryByRole("button",{name:"Install supported version"})).toBeNull()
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
