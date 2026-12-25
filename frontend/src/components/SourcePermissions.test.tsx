import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { SourcePermissions } from "./SourcePermissions"
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it("requires explicit authorization, tests the real connector endpoint and revokes", async()=>{
  let enabled=false
  let tested=false
  const posts:unknown[]=[]
  const meta=()=>({allowed:enabled,configured:enabled,permission_supported:true,access:enabled?"licensed":"license_required",mode:enabled?"active":"disabled",available:0,checked:null,error:null,detail:"Guest listing interface"})
  vi.stubGlobal("fetch", async (url:string, opts:RequestInit)=>{
    const path=url.replace("/api/profile/discovery","")
    if(path==="/config")return Response.json({sources:{linkedin:"LinkedIn",indeed:"Indeed"}})
    if(path==="/sources")return Response.json({linkedin:meta(),indeed:{allowed:false,access:"manual_only",permission_supported:false,detail:"No supported interface"}})
    if(path==="/sources/linkedin/permission"){
      const body=JSON.parse(String(opts.body))
      posts.push(body)
      enabled=body.enabled
      return Response.json(meta())
    }
    if(path==="/sources/linkedin/test"){
      tested=true
      return Response.json({ok:true,rows:2})
    }
    throw new Error("Unexpected request "+url)
  })
  const cache=new QueryClient({defaultOptions:{queries:{retry:false}}})
  render(<QueryClientProvider client={cache}><SourcePermissions/></QueryClientProvider>)
  await screen.findByText("LinkedIn")
  expect(screen.getByText("No direct interface")).toBeTruthy()
  const activate=screen.getByRole("button",{name:"Activate authorized connector"}) as HTMLButtonElement
  expect(activate.disabled).toBe(true)
  fireEvent.change(screen.getByPlaceholderText("Written authorization or agreement reference"),{target:{value:"synthetic scope reference"}})
  expect(activate.disabled).toBe(true)
  fireEvent.click(screen.getByRole("checkbox"))
  fireEvent.click(activate)
  await screen.findByText("Authorized by owner")
  expect(posts[0]).toEqual({enabled:true,confirmed:true,reference:"synthetic scope reference"})
  fireEvent.click(screen.getByRole("button",{name:"Test connection"}))
  await screen.findByText("Connection responded; 2 results returned. Nothing was saved.")
  expect(tested).toBe(true)
  fireEvent.click(screen.getByRole("button",{name:"Revoke access"}))
  await waitFor(()=>expect(posts[1]).toEqual({enabled:false,confirmed:false,reference:""}))
  await screen.findByText("Disabled")
})
