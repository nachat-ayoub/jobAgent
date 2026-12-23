import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, expect, it, vi } from "vitest"
import { OllamaSetup } from "./OllamaSetup"

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })
function mount() {
  return render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><OllamaSetup/></MemoryRouter></QueryClientProvider>)
}

it("requires confirmation for a download and separate model activation", async () => {
  let installed = false
  let provider = "template"
  const requests: unknown[] = []
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false)
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      requests.push([url, JSON.parse(String(options.body))])
      if (url.endsWith("/pull")) installed = true
      if (url.endsWith("/select")) provider = "ollama"
    }
    return Response.json({ binary_found: true, reachable: true, installed: installed ? ["qwen3:0.6b"] : [],
      supported: {"qwen3:0.6b":installed,"qwen3:1.7b":false}, configured_model: "qwen3:0.6b", provider,
      busy:false, pull:null })
  })
  mount()
  const model = (await screen.findByRole("heading", {name:"Qwen3 0.6B"})).closest(".ollama-model")!
  fireEvent.click(within(model as HTMLElement).getByRole("button", {name:"Download model"}))
  expect(requests).toEqual([])
  confirm.mockReturnValue(true)
  fireEvent.click(within(model as HTMLElement).getByRole("button", {name:"Download model"}))
  const use = await within(model as HTMLElement).findByRole("button", {name:"Use for CV generation"})
  expect(provider).toBe("template")
  fireEvent.click(use)
  expect(await screen.findByText("qwen3:0.6b selected for CV generation.")).toBeTruthy()
  await waitFor(() => expect(requests).toEqual([
    ["/api/profile/settings/ollama/pull",{model:"qwen3:0.6b"}],
    ["/api/profile/settings/ollama/select",{model:"qwen3:0.6b"}],
  ]))
})

it("offers copyable official installation steps but never installs software automatically", async () => {
  const fetch = vi.fn(async () => Response.json({binary_found:false,reachable:false,installed:[],
    supported:{"qwen3:0.6b":false,"qwen3:1.7b":false},configured_model:"qwen3:0.6b",provider:"template",busy:false,pull:null}))
  vi.stubGlobal("fetch",fetch)
  const clipboard=vi.fn(async()=>{})
  Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:clipboard}})
  mount()
  expect(await screen.findByRole("link",{name:/Official Linux installation guide/})).toHaveProperty("href","https://docs.ollama.com/linux")
  fireEvent.click(screen.getByRole("button",{name:"Copy install command"}))
  await waitFor(()=>expect(clipboard).toHaveBeenCalledWith("curl -fsSL https://ollama.com/install.sh | sh"))
  expect(fetch).toHaveBeenCalledOnce()
  expect(screen.getAllByRole("button",{name:"Download model"}).every(button=>(button as HTMLButtonElement).disabled)).toBe(true)
})

it("shows current layer progress and can cancel the local download request", async () => {
  let cancelled=false
  vi.stubGlobal("fetch",async(url:string,options:RequestInit)=>{
    if (options.method==="POST") {
      expect(url.endsWith("/cancel")).toBe(true)
      cancelled=true
    }
    return Response.json({binary_found:true,reachable:true,installed:[],supported:{"qwen3:0.6b":false,"qwen3:1.7b":false},
      configured_model:"qwen3:0.6b",provider:"template",busy:!cancelled,pull:{
        model:"qwen3:0.6b",state:cancelled?"cancelled":"downloading",
        phase:cancelled?"Download request cancelled. Ollama may retain partial data.":"Downloading model layer",completed:5,total:10,known_completed:500000000,known_total:1000000000,elapsed_seconds:15,eta_seconds:12,
      }})
  })
  mount()
  expect(await screen.findByRole("progressbar",{name:"Known model layers download"})).toBeTruthy()
  expect(screen.getByText(/50% of known layers/)).toBeTruthy()
  expect(screen.getByText(/500.0 MB left/)).toBeTruthy()
  expect(screen.getByText(/Estimated time left 12s/)).toBeTruthy()
  fireEvent.click(screen.getByRole("button",{name:"Cancel download request"}))
  expect(await screen.findByText(/Ollama may retain partial data/)).toBeTruthy()
})


it("offers installed custom models without automatically downloading or running them", async () => {
  let model = "qwen3:0.6b", provider = "template"
  const requests: unknown[] = []
  vi.spyOn(window, "confirm").mockReturnValue(true)
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      const body = JSON.parse(String(options.body))
      requests.push([url, body])
      model = body.model
      provider = "ollama"
    }
    return Response.json({binary_found:true, reachable:true, installed:["custom/llama:small", "gemma:2b", "qwen3:0.6b"],
      supported:{"qwen3:0.6b":true,"qwen3:1.7b":false}, configured_model:model, provider, busy:false, pull:null})
  })
  mount()
  const picker = await screen.findByLabelText("Installed local model")
  fireEvent.change(picker, {target:{value:"custom/llama:small"}})
  expect(requests).toEqual([])
  fireEvent.click(screen.getByRole("button",{name:"Use selected model"}))
  expect(await screen.findByText("custom/llama:small selected for CV generation.")).toBeTruthy()
  expect(requests).toEqual([["/api/profile/settings/ollama/select",{model:"custom/llama:small"}]])
  await waitFor(()=>expect((screen.getByRole("button",{name:"Selected for CV generation"}) as HTMLButtonElement).disabled).toBe(true))
})
