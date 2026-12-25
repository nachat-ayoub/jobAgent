import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { ShieldCheck, ExternalLink } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { discover, type SourceStatus, type Settings } from "@/lib/discovery"

function PermissionCard({ source, title, status }: {source: string; title: string; status: SourceStatus}) {
  const cache = useQueryClient()
  const [reference, setReference] = useState("")
  const [confirmed, setConfirmed] = useState(false)
  const change = useMutation({
    mutationFn: (enabled: boolean) => discover<SourceStatus>("/sources/" + source + "/permission", { enabled, confirmed, reference: enabled ? reference : "" }),
    onSuccess: async () => {
      setReference("")
      setConfirmed(false)
      await cache.invalidateQueries({queryKey:["discovery","sources"]})
    },
  })
  const test = useMutation({
    mutationFn: () => discover<{ok: boolean; error?: string; rows?: number}>("/sources/" + source + "/test", {}),
    onSuccess: () => cache.invalidateQueries({queryKey:["discovery","sources"]}),
  })
  const enabled = !!status.allowed
  const disabled = change.isPending || test.isPending
  return <section className="rounded-xl border bg-background/40 p-4 flex flex-col gap-3" aria-label={title + " direct access"}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold">{title}</h3>
      <Badge variant={enabled ? "secondary" : "outline"}>{enabled ? "Authorized by owner" : status.permission_supported ? "Disabled" : "No direct interface"}</Badge>
    </div>
    <p className="text-sm text-muted-foreground">{status.detail}</p>
    {status.website && <a className="underline inline-flex items-center gap-1 text-sm" href={status.website} target="_blank" rel="noreferrer">Provider / authorization information <ExternalLink size={13}/></a>}
    {status.permission_supported && !enabled && <>
      <label className="text-sm font-medium">Provider authorization reference
        <Input className="mt-1" value={reference} maxLength={500} autoComplete="off" placeholder="Written authorization or agreement reference" onChange={e=>setReference(e.target.value)}/>
      </label>
      <label className="flex gap-2 items-start text-sm"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I have obtained authorization from this provider for this exact interface and use case.</label>
      <Button type="button" disabled={!confirmed || !reference.trim() || disabled} onClick={()=>change.mutate(true)}>Activate authorized connector</Button>
    </>}
    {status.permission_supported && enabled && <div className="flex flex-wrap gap-2">
      <Button type="button" disabled={disabled || status.mode !== "active"} onClick={()=>test.mutate()}>{test.isPending ? "Testing…" : "Test connection"}</Button>
      <Button type="button" variant="outline" disabled={disabled} onClick={()=>change.mutate(false)}>Revoke access</Button>
    </div>}
    {!status.permission_supported && <p className="text-sm">Use indexed discovery or native job alerts. A direct connector cannot be enabled without a supported authorized interface.</p>}
    {change.error && <p role="alert" className="text-sm">{change.error.message}</p>}
    {test.error && <p role="alert" className="text-sm">{test.error.message}</p>}
    {test.data && <p role="status" className="text-sm">{test.data.ok ? "Connection responded; " + (test.data.rows ?? 0) + " results returned. Nothing was saved." : test.data.error}</p>}
    {status.error && <p className="text-xs text-muted-foreground">Last check: {status.error}</p>}
  </section>
}

export function SourcePermissions() {
  const sources = useQuery({queryKey:["discovery","sources"],queryFn:()=>discover<Record<string,SourceStatus>>("/sources")})
  const cfg = useQuery({queryKey:["discovery","config"],queryFn:()=>discover<Settings>("/config")})
  const entries = Object.entries(sources.data ?? {}).filter(([,s])=>s.access === "license_required" || s.access === "licensed" || s.access === "manual_only")
  return <Card className="panel profile">
    <h2 className="flex gap-2 items-center"><ShieldCheck size={20}/>Source permissions</h2>
    <p className="text-sm text-muted-foreground">Direct access is separate from job alerts and search-engine results. Authorization must come from the platform. The reference is stored privately on this computer; activation does not guarantee the platform will accept a connection.</p>
    {sources.isPending && <p role="status">Loading permissions…</p>}
    {sources.error && <p role="alert">{sources.error.message}</p>}
    <div className="grid gap-3 md:grid-cols-2">{entries.map(([source,status])=><PermissionCard key={source} source={source} title={cfg.data?.sources[source] ?? source} status={status}/>)}</div>
  </Card>
}
