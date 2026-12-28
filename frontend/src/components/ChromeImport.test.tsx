import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { ChromeImport } from "./ChromeImport"

afterEach(() => { cleanup(); vi.unstubAllGlobals() })
it("previews pasted jobs, excludes duplicates and imports only reviewed choices", async () => {
  const batch = {format:"jobagent-collector-v1",jobs:[{}, {}, {}]}
  const calls: unknown[] = []
  vi.stubGlobal("fetch", async (url:string, options:RequestInit) => {
    calls.push(JSON.parse(String(options.body)))
    return Response.json(url.endsWith("/preview") ? ["new","new","saved"].map((status,index) => ({
      status,index,title:"Job "+index,url:"https://wellfound.com/jobs/"+index,source:"wellfound",
    })) : {added:1,skipped:0})
  })
  render(<QueryClientProvider client={new QueryClient()}><ChromeImport sources={{wellfound:"Wellfound"}}/></QueryClientProvider>)
  const paste = screen.getByLabelText("Collector batch")
  fireEvent.change(paste,{target:{value:"broken"}})
  fireEvent.click(screen.getByText("Preview jobs"))
  expect(await screen.findByRole("alert")).toBeTruthy()
  expect(calls).toHaveLength(0)
  fireEvent.change(paste,{target:{value:JSON.stringify(batch)}})
  fireEvent.click(screen.getByText("Preview jobs"))
  expect(await screen.findByLabelText("Job 2")).toHaveProperty("disabled",true)
  expect(calls).toEqual([batch])
  fireEvent.click(screen.getByLabelText("Job 0"))
  fireEvent.click(screen.getByText("Import selected (1)"))
  expect(await screen.findByText(/Saved 1/)).toBeTruthy()
  expect(calls[1]).toEqual({batch,selected:[1]})
})
