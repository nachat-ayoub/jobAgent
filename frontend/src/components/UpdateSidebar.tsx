import { version } from "../../package.json"
import { useQuery } from "@tanstack/react-query"
import { ArrowUpCircle, CheckCircle2, Download, LoaderCircle } from "lucide-react"
import { NavLink } from "react-router-dom"
import { updateRequest, updateSummaryKey, type UpdateStatus } from "@/lib/app-update"

const CHECK_INTERVAL = 10 * 60 * 1000

export function UpdateSidebar({ connected, onNavigate }: {connected:boolean; onNavigate:()=>void}) {
  const summary = useQuery({
    queryKey:updateSummaryKey, enabled:connected,
    queryFn:():Promise<UpdateStatus>=>updateRequest("/summary"),
    retry:false, staleTime:CHECK_INTERVAL, refetchInterval:query=>query.state.data?.running?5000:CHECK_INTERVAL,
    refetchOnWindowFocus:false,
  })
  const data = connected && !summary.isError ? summary.data : undefined
  const updating = !!data?.running
  const newer = !!(data?.available && data.latest && data.current !== data.latest)
  const current = !!(data?.latest && data.current === data.latest)
  const label = updating ? "Updating…" : newer ? "Update available" : current ? "Up to date" : "Check for updates"
  const installed = data?.version ?? version
  const latest = newer && data?.latest_version && data.latest_version !== installed ? " · v"+data.latest_version : ""
  const Icon = updating ? LoaderCircle : newer ? ArrowUpCircle : current ? CheckCircle2 : Download
  return <div className="sidebar-update">
    <NavLink to="/updates" className={({isActive})=>"sidebar-update-link"+(isActive?" active":"")+(newer&&!updating?" update-ready":"")}
      title={label+latest+" · Installed v"+installed} aria-label={"JobAgent v"+installed+" · "+label+latest}
      onClick={onNavigate}>
      <span className="sidebar-update-icon"><Icon size={19} aria-hidden="true" className={updating?"animate-spin":undefined}/>{newer&&!updating&&<i className="update-dot"/>}</span>
      <div className="sidebar-update-copy"><strong>JobAgent <span>v{installed}</span></strong>
        <small>{label}{latest}</small>
      </div>
    </NavLink>
  </div>
}
