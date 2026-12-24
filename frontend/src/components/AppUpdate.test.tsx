import { cleanup,fireEvent,render,screen,waitFor } from "@testing-library/react"
import { QueryClient,QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach,expect,it,vi } from "vitest"
import { AppUpdateSettings } from "./AppUpdate"

afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.restoreAllMocks()})

it("checks first and requires approval of exact revision before starting",async()=>{
  const current="a".repeat(40),latest="b".repeat(40)
  let checked=false,started=false
  const posts:unknown[]=[]
  vi.stubGlobal("fetch",async(url:string,options:RequestInit)=>{
    if(url.endsWith("/check")){checked=true;posts.push(url)}
    if(url.endsWith("/install")){started=true;posts.push(JSON.parse(String(options.body)));return Response.json({running:true,target:latest})}
    return Response.json({version:"0.3.5",available:true,current,latest:checked?latest:null,running:started,
      last:started?{state:"running",stage:"backup",message:"Creating backup",target:latest}:null})
  })
  const ask=vi.spyOn(window,"confirm").mockReturnValue(false)
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter><AppUpdateSettings/></MemoryRouter></QueryClientProvider>)
  const check=await screen.findByRole("button",{name:"Check for updates"})
  await waitFor(()=>expect((check as HTMLButtonElement).disabled).toBe(false))
  expect(screen.queryByRole("button",{name:"Update JobAgent"})).toBeNull()
  fireEvent.click(check)
  const update=await screen.findByRole("button",{name:"Update JobAgent"})
  fireEvent.click(update)
  expect(posts).toEqual(["/api/profile/settings/app-update/check"])
  ask.mockReturnValue(true)
  fireEvent.click(update)
  await screen.findByText("Creating backup")
  expect(posts[1]).toEqual({revision:latest,confirm:true})
  expect(screen.getByRole("progressbar")).toBeTruthy()
})
