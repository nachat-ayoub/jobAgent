import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { IntegrationKey } from "./IntegrationKey"

afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.restoreAllMocks()})

for (const service of ["tavily","jooble","discord"] as const) {
  it("saves and removes "+service+" secret without ever reading it back", async()=>{
    const posts: unknown[] = []
    let configured = false
    const secret = "synthetic-secret"
    vi.stubGlobal("fetch",async(url:string,opts:RequestInit)=>{
      expect(url).toBe("/api/profile/integration-keys/"+service)
      if(opts.method==="POST"){
        const body = JSON.parse(String(opts.body))
        posts.push(body)
        configured=body.action==="save"
      }
      return Response.json({configured, present:configured, unsafe:false})
    })
    vi.spyOn(window,"confirm").mockReturnValue(true)
    const cache = new QueryClient({defaultOptions:{queries:{retry:false}}})
    render(<QueryClientProvider client={cache}><MemoryRouter><IntegrationKey service={service}/></MemoryRouter></QueryClientProvider>)
    const input=await screen.findByPlaceholderText("Paste your credential here") as HTMLInputElement
    expect(input.type).toBe("password")
    fireEvent.change(input,{target:{value:secret}})
    const save=screen.getByRole("button",{name:/^Save /}) as HTMLButtonElement
    expect(save.disabled).toBe(true)
    fireEvent.click(screen.getByRole("checkbox"))
    fireEvent.click(save)
    await screen.findByText("Saved locally")
    expect(posts).toEqual([{action:"save",key:secret,confirm:true,replace:false}])
    expect(screen.queryByPlaceholderText("Paste your credential here")).toBeNull()
    expect(JSON.stringify(cache.getQueryData(["integration-keys",service]))).not.toContain(secret)
    fireEvent.click(screen.getByRole("button",{name:"Replace credential"}))
    expect((await screen.findByPlaceholderText("Paste your credential here") as HTMLInputElement).value).toBe("")
    fireEvent.click(screen.getByRole("button",{name:"Cancel"}))
    fireEvent.click(screen.getByRole("button",{name:"Remove credential"}))
    await waitFor(()=>expect(posts[1]).toEqual({action:"remove",confirm:true}))
    await screen.findByText("Not configured")
  })
}
