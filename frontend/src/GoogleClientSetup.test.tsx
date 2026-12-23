import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { GmailSettings } from "@/pages/Inbox"
import { CalendarSettingsCard } from "@/pages/Interviews"

afterEach(()=>{cleanup();vi.unstubAllGlobals()})

for (const service of ["gmail","calendar"] as const) {
  const name=service==="gmail"?"Gmail":"Calendar"
  it(name+" uploads locally without connecting and then presents consent action",async()=>{
    let configured=false, pending=false
    const posts: string[]=[]
    vi.stubGlobal("fetch", async(url:string,opts:RequestInit)=>{
      if(opts.method==="POST"){
        posts.push(url)
        if(url.endsWith("/client")){
          expect(opts.body).toBeInstanceOf(File)
          expect(opts.headers).toMatchObject({"Content-Type":"application/json"})
          configured=true
          return Response.json({configured:true})
        }
        pending=true
        return Response.json({url:"https://accounts.google.com/example"})
      }
      return Response.json({configured,account:null,pending,error:null,timezone:"Africa/Casablanca",calendar_id:null,
        client_path:"/tmp/private/"+service+"/client.json",client_install_command:"install mock",client_present:configured})
    })
    const cache=new QueryClient({defaultOptions:{queries:{retry:false}}})
    render(<QueryClientProvider client={cache}><MemoryRouter>{service==="gmail"?<GmailSettings/>:<CalendarSettingsCard/>}</MemoryRouter></QueryClientProvider>)
    const guide=await screen.findByRole("region",{name:name+" setup"})
    expect(within(guide).getByRole("link",{name:/Open OAuth clients/}).getAttribute("href")).toContain("console.cloud.google.com")
    const file=new File(['{"installed":{}}'],"desktop.json",{type:"application/json"})
    fireEvent.change(within(guide).getByLabelText("Downloaded "+name+" OAuth client JSON"),{target:{files:[file]}})
    expect(posts).toEqual([])
    fireEvent.click(within(guide).getByRole("button",{name:"Save client JSON"}))
    const connect=await screen.findByRole("button",{name:service==="gmail"?"Connect read access":"Connect Calendar"})
    expect(posts).toEqual(["/api/profile/"+service+"/client"])
    expect((connect as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(connect)
    expect(await screen.findByRole("link",{name:/Continue to Google authorization/})).toBeTruthy()
    await waitFor(()=>expect(posts[1]).toContain("/"+service+"/connect"))
  })
}
