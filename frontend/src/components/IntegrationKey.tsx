import { useId, useRef, useState } from "react"
import { ArrowUpRight, KeyRound, ShieldCheck } from "lucide-react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { profileRequest, ProfileError } from "@/lib/profile"
import { Badge } from "@/components/ui/badge"

const providers = {
  tavily: {
    name: "Tavily", label: "Tavily API key", url: "https://app.tavily.com/", link: "Get a free API key",
    permission: "I am using a free Tavily key, with paid overage disabled, and have checked the provider terms.",
    detail: "Web-wide job discovery. Basic searches use one credit; JobAgent keeps its local usage limits.",
  },
  jooble: {
    name: "Jooble Morocco", label: "Jooble Morocco API key", url: "https://ma.jooble.org/api/about", link: "Get an authorized API key",
    permission: "My Jooble grant permits scheduled searches, local storage and analysis, and any private notifications I enable.",
    detail: "Regional job discovery using the official Jooble API.",
  },
  discord: {
    name: "Discord", label: "Discord bot token", url: "https://discord.com/developers/applications", link: "Open Developer Portal",
    permission: "This is my bot token for a private Discord server I own.",
    detail: "Create a bot in the Developer Portal and copy its token from Bot. Invite it to your own server using the bot and applications.commands scopes.",
  },
} as const
type Service = keyof typeof providers
type KeyStatus = {present: boolean; configured: boolean; unsafe: boolean}

export function IntegrationKey({service, blocked = false}: {service:Service; blocked?: boolean}) {
  const provider = providers[service]
  const cache = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const inputId = useId()
  const [entered,setEntered] = useState(false)
  const [edit,setEdit] = useState(false)
  const [confirm,setConfirm] = useState(false)
  const [busy,setBusy] = useState(false)
  const [notice,setNotice] = useState("")
  const [error,setError] = useState("")
  const path = "/integration-keys/"+service
  const status = useQuery({
    queryKey:["integration-keys",service], queryFn:async():Promise<KeyStatus> => (await profileRequest(path)).json(),
    retry:false,
  })
  const data = status.data
  function clear() {
    if (input.current) input.current.value = ""
    setEntered(false); setConfirm(false); setEdit(false)
  }
  async function change(remove = false) {
    if (!data || busy || blocked || data.unsafe) return
    const key = input.current?.value.trim()
    if (remove) {
      if (!window.confirm("Remove the locally saved "+provider.label+"? Existing records will be retained.")) return
    } else if (!key || !confirm) return
    if (!remove && data.present && !window.confirm("Replace your saved "+provider.label+"?")) return
    setBusy(true); setError(""); setNotice("")
    try {
      const response = await profileRequest(path,{
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify(remove ? {action:"remove",confirm:true} : {action:"save",key,confirm:true,replace:data.present}),
      })
      const next:KeyStatus = await response.json()
      cache.setQueryData(["integration-keys",service],next)
      clear()
      setNotice(remove ? "Credential removed. Your saved records are unchanged." :
        service==="discord" ? "Token saved privately. Enter your user and server IDs below." :
          "API key saved privately. Enable the source in Internship discovery when ready.")
      await cache.invalidateQueries({queryKey:service==="discord"?["discord"]:["discovery","sources"]})
    } catch (err) {
      // Never render the raw error from a credential-bearing request unless it is
      // one of the deliberately sanitized server messages.
      setError(err instanceof ProfileError ? err.message : "Could not update the credential. Try again.")
      clear()
      await status.refetch()
    } finally {setBusy(false)}
  }
  return <section className="rounded-xl border bg-background/40 p-4 flex flex-col gap-3" aria-label={provider.name+" credential"}>
    <div className="flex flex-wrap gap-2 items-center justify-between">
      <h3 className="flex items-center gap-2 font-semibold"><KeyRound size={17} aria-hidden="true"/>{provider.label}</h3>
      {data && <Badge variant={data.configured?"secondary":"outline"}>{data.configured?"Saved locally":data.unsafe?"Storage needs attention":data.present?"Invalid credential":"Not configured"}</Badge>}
    </div>
    <p className="text-sm text-muted-foreground">{provider.detail} <a className="underline inline-flex items-center gap-1" href={provider.url} target="_blank" rel="noreferrer">{provider.link}<ArrowUpRight size={13}/></a></p>
    {status.isPending && <p role="status">Checking local credential…</p>}
    {status.error && <p role="alert">{status.error instanceof ProfileError && status.error.status===401 ? <Link to="/profile">Unlock My profile to manage credentials</Link> : "Could not check credential status."} <Button type="button" size="sm" onClick={()=>void status.refetch()}>Refresh status</Button></p>}
    {data?.unsafe && <p role="alert">Your local credential file or folder has unsafe permissions. Check its owner and permissions (file 0600, folder 0700). JobAgent will not overwrite it.</p>}
    {blocked && <p className="text-sm">Disable the Discord bot and save its settings below before replacing or removing its token.</p>}
    {data && !data.unsafe && !blocked && <>
      {(!data.present || edit) ? <div className="flex flex-col gap-3">
        <label htmlFor={inputId} className="text-sm font-medium">{data.present?"New ":""}{provider.label}</label>
        <Input id={inputId} ref={input} type="password" autoComplete="off" spellCheck={false} maxLength={300} placeholder="Paste your credential here" disabled={busy} onChange={e=>setEntered(!!e.currentTarget.value.trim())}/>
        <label className="flex gap-2 items-start text-sm"><input type="checkbox" checked={confirm} disabled={busy} onChange={e=>setConfirm(e.target.checked)}/>{provider.permission}</label>
        <div className="flex gap-2 flex-wrap">
          <Button type="button" variant="default" disabled={!entered || !confirm || busy} onClick={()=>void change()}>{busy?"Saving locally…":data.present?"Replace credential":"Save "+provider.label}</Button>
          {edit && <Button type="button" disabled={busy} onClick={clear}>Cancel</Button>}
        </div>
      </div>:<div className="flex flex-wrap gap-2">
        <Button type="button" disabled={busy} onClick={()=>{setEdit(true);setNotice("");setError("")}}>Replace credential</Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={()=>void change(true)}>Remove credential</Button>
      </div>}
    </>}
    <p className="flex gap-2 items-start text-xs text-muted-foreground"><ShieldCheck size={15} className="shrink-0" aria-hidden="true"/>Stored on this computer only, outside Git. Never displayed again. Saving does not test the connection.</p>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </section>
}
