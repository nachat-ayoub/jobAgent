import { useEffect, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowDownToLine, CheckCircle2, Copy, RefreshCw } from "lucide-react"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Badge, SectionHeader } from "@/components/ui/workspace"
import { profileRequest, ProfileError } from "@/lib/profile"

type UpdateState = {
  state: "running" | "complete" | "failed"
  stage: string
  message: string
  backup?: string | null
  target?: string
  updated?: number
}
type Status = {
  version: string; available: boolean; running: boolean; current: string | null
  latest: string | null; reason: string | null; last: UpdateState | null
}
const key = ["settings", "app-update"] as const
const recovery = "./jobagent update && ./jobagent start && ./jobagent status"

async function request(path = "", body?: unknown) {
  return (await profileRequest("/settings/app-update"+path,body===undefined?{}:{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  })).json()
}

export function AppUpdateSettings() {
  const cache = useQueryClient()
  const [waiting, setWaiting] = useState(false)
  const [copied, setCopied] = useState(false)
  const [requestedAt, setRequestedAt] = useState(0)
  const status = useQuery({queryKey:key,queryFn:():Promise<Status>=>request(),retry:false,
    refetchInterval:query => waiting || query.state.data?.running ? 2500 : false})
  const check = useMutation({mutationFn:():Promise<Status>=>request("/check",{}),
    onSuccess:data=>cache.setQueryData(key,data)})
  const install = useMutation({mutationFn:(revision:string)=>request("/install",{revision,confirm:true}),
    onMutate:()=>{setRequestedAt(Date.now()/1000);setWaiting(true)}, onSuccess:()=>void status.refetch(),
    onError:error=>{if(error instanceof ProfileError) setWaiting(false); void status.refetch()}})
  const data = status.data
  const busy = waiting || !!data?.running
  const available = data?.available && data.latest && data.current !== data.latest
  useEffect(()=>{
    if (waiting && data?.last && data.last.state !== "running" && !data.running && !install.isPending && !status.isError) {
      if (data.last.target !== install.variables || (data.last.updated ?? 0) < Math.floor(requestedAt)-1) return
      if (data.last.state === "complete") window.location.reload()
      else setWaiting(false)
    }
  },[waiting,data,install.isPending,install.variables,status.isError,requestedAt])
  return <Card className="panel profile">
    <SectionHeader title="JobAgent updates" description="Check GitHub for new app releases and update this local installation." action={
      data ? <Badge tone={busy?"info":"neutral"}>{busy?"Updating":"v"+data.version}</Badge> : undefined
    }/>
    <div className="rounded-xl border p-4 flex flex-wrap justify-between items-center gap-3">
      <div><h3 className="font-semibold">Installed version</h3><p>{data?.version ? "v"+data.version : "Checking…"}</p>
        {data?.current && <small>Git revision {data.current.slice(0,8)}</small>}
      </div>
      <div><h3 className="font-semibold">GitHub main</h3>
        <p>{available ? "Update available" : data?.latest && data.latest===data.current ? "Up to date" : "Not checked"}</p>
        {data?.latest && <small>Git revision {data.latest.slice(0,8)}</small>}
      </div>
    </div>
    <p>Updating creates a verified backup, installs the confirmed Git revision, rebuilds dependencies, restarts the service, and checks its health. Your private profile, searches and connected accounts are not replaced.</p>
    <div className="profile-actions">
      <Button type="button" disabled={!data?.available || busy || check.isPending} onClick={()=>check.mutate()}><RefreshCw aria-hidden="true"/>{check.isPending?"Checking GitHub…":"Check for updates"}</Button>
      {available && <Button type="button" variant="default" disabled={busy || check.isPending || install.isPending} onClick={()=>{
        if(window.confirm("Update JobAgent to Git revision "+data.latest!.slice(0,8)+"? JobAgent will back up your workspace, temporarily stop the server, rebuild and restart automatically.")) install.mutate(data.latest!)
      }}><ArrowDownToLine aria-hidden="true"/>Update JobAgent</Button>}
    </div>
    {!busy && data?.reason && <div className="flex flex-col gap-2" role="status"><p>{data.reason}</p>
      {data.reason.includes("writable by other users") && <><p>From your JobAgent directory (if you own it), remove group and other write permission. This does not change your own access.</p><pre>chmod go-w .</pre><Button type="button" size="sm" onClick={()=>void navigator.clipboard.writeText("chmod go-w .").then(()=>setCopied(true)).catch(()=>setCopied(false))}><Copy aria-hidden="true"/>{copied?"Copied":"Copy permission fix"}</Button></>}
      <Button type="button" size="sm" disabled={status.isFetching} onClick={()=>void status.refetch()}><RefreshCw aria-hidden="true"/>Refresh status</Button>
    </div>}
    {check.error && <p role="alert">{check.error.message}</p>}
    {install.error instanceof ProfileError && <p role="alert">{install.error.message}</p>}
    {status.error && !busy && <p role="alert">{status.error instanceof ProfileError && status.error.status===401?<Link to="/profile">Unlock My profile to manage updates.</Link>:"Could not check update status."}</p>}
    {busy && <div className="rounded-xl border p-4" role="status" aria-live="polite">
      <p className="font-semibold">{status.isError?"Reconnecting to JobAgent…":data?.last?.state==="running"?data.last.message:"Starting update…"}</p>
      <progress aria-label="Updating JobAgent" />
      <p>Keep your PC awake and this tab open if you want to see the result. During rebuilding the dashboard may be unavailable. It will reload when the service confirms success. Update duration depends on dependencies and your connection.</p>
      {install.isError && !data?.running && status.isSuccess && <Button type="button" onClick={()=>{setWaiting(false);install.reset();void status.refetch()}}>Return to update controls</Button>}
    </div>}
    {!busy && data?.last?.state==="complete" && <p role="status"><CheckCircle2 size={16} className="inline" aria-hidden="true"/> Last update completed. {data.last.backup && "Backup: "+data.last.backup}</p>}
    {!busy && data?.last?.state==="failed" && <p role="alert">{data.last.message}{data.last.backup && " Backup: "+data.last.backup}</p>}
    <details className="rounded-lg border p-3" open={busy || data?.last?.state==="failed" || undefined}>
      <summary>Terminal recovery if the updater cannot finish</summary>
      <p>Updates do not need administrator access. If the service stays disconnected for a long time, open your JobAgent directory and run:</p>
      <pre>{recovery}</pre>
      <Button type="button" size="sm" onClick={async()=>{try{await navigator.clipboard.writeText(recovery);setCopied(true)}catch{setCopied(false)}}}><Copy aria-hidden="true"/>{copied?"Copied":"Copy recovery command"}</Button>
      <p>Never force-reset the repository or restore a backup just to update. Read any build error first.</p>
    </details>
  </Card>
}
