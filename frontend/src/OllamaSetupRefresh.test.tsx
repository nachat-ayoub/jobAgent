import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { OllamaSetup } from "@/components/OllamaSetup"

afterEach(() => {cleanup(); vi.unstubAllGlobals()})

it("explicit Ollama refresh bypasses cached status inventory", async () => {
  const calls: string[] = []
  vi.stubGlobal("fetch", async (url: string) => {
    calls.push(url)
    return Response.json({binary_found:true,reachable:true,installed:[],
      supported:{"qwen3:0.6b":false,"qwen3:1.7b":false},configured_model:"qwen3:0.6b",
      provider:"template",busy:false,pull:null})
  })
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}})
  render(<QueryClientProvider client={client}><MemoryRouter><OllamaSetup/></MemoryRouter></QueryClientProvider>)
  await screen.findByText("Ollama connected")
  fireEvent.click(screen.getByRole("button",{name:"Refresh Ollama status"}))
  await waitFor(() => expect(calls.some(url => url.endsWith("/settings/ollama?refresh=true"))).toBe(true))
  expect(calls.filter(url => url.endsWith("/settings/ollama"))).toHaveLength(1)
})
