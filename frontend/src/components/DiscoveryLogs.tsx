import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { ChevronDown, ChevronLeft, ChevronRight, ClipboardCopy, FileText, RefreshCw, Search } from "lucide-react"
import { Link } from "react-router-dom"
import { Badge, EmptyState, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { discover } from "@/lib/discovery"
import { parseDateTime } from "@/lib/dates"
import { ProfileError } from "@/lib/profile"
import "./discovery-logs.css"

type DiscoveryLog = {
  time: string; event: string; source?: string | null; run?: number | null;
  status?: string; duration_ms?: number; rows?: number; added?: number; seen?: number;
  existing?: number; filtered?: number; planned?: number; offset?: number;
}
type LogResponse = { entries: DiscoveryLog[]; cap_bytes: number; available: boolean }
type Level = "info" | "success" | "warning" | "error"
const LIMIT = 100
const PAGE_SIZE = 25
const levels: Record<Level,{label:string; tone:"info"|"success"|"warning"|"danger"}> = {
  info:{label:"Info",tone:"info"}, success:{label:"Success",tone:"success"},
  warning:{label:"Warning",tone:"warning"}, error:{label:"Error",tone:"danger"},
}
const events: Record<string,string> = {
  search_started:"Search started", search_finished:"Search finished", source_skipped:"Source skipped",
  request_started:"Request started", request_retry_queued:"Retry queued", request_finished:"Request finished",
  query_results:"Query results", search_error:"Search error", analysis_deferred:"Analysis deferred",
  mode_changed:"Source mode changed",
}
const statuses: Record<string,string> = {
  rate_limit:"Rate limit", access_denied:"Access denied", authentication:"Authentication",
  worker_error:"Worker error", internal_error:"Internal error", not_found:"Not found",
  local_analysis_pending:"Analysis pending", unsupported_location:"Unsupported location",
  not_authorized:"Not authorized", deferred:"Deferred", limited:"Run limit", completed:"Completed",
}
const errorStatuses = new Set(["failed","worker_error","internal_error","error","access_denied","authentication","timeout","not_found"])
const warningStatuses = new Set(["rate_limit","deferred","limited","partial","paused","cancelled","interrupted","not_authorized","unsupported_location","local_analysis_pending","disabled"])
function human(value:string) {
  const clean=value.replaceAll("_"," ")
  return clean.charAt(0).toUpperCase()+clean.slice(1)
}
function severity(entry:DiscoveryLog):Level {
  if(entry.event==="search_error" || errorStatuses.has(entry.status ?? "")) return "error"
  if(entry.event==="source_skipped" || entry.event==="request_retry_queued" || entry.event==="analysis_deferred" ||
    (entry.event!=="mode_changed" && warningStatuses.has(entry.status ?? ""))) return "warning"
  if(entry.status==="completed") return "success"
  return "info"
}
function eventName(entry:DiscoveryLog) {return events[entry.event] ?? human(entry.event)}
function sourceLabel(entry:DiscoveryLog,sources:Record<string,string>) {return entry.source ? sources[entry.source] ?? human(entry.source) : "Search-wide"}
function statusName(entry:DiscoveryLog) {return entry.status ? statuses[entry.status] ?? human(entry.status) : levels[severity(entry)].label}
function measures(entry:DiscoveryLog) {
  return [
    entry.duration_ms != null ? [entry.duration_ms < 1000 ? entry.duration_ms+" ms" : (entry.duration_ms/1000).toFixed(2)+" s","Duration"] : null,
    entry.rows != null ? [String(entry.rows),"Rows"] : null,
    entry.seen != null ? [String(entry.seen),"Seen"] : null,
    entry.added != null ? [String(entry.added),"New"] : null,
    entry.existing != null ? [String(entry.existing),"Existing"] : null,
    entry.filtered != null ? [String(entry.filtered),"Filtered"] : null,
    entry.planned != null ? [String(entry.planned),"Planned"] : null,
    entry.offset != null ? [String(entry.offset),"Offset"] : null,
  ].filter((value):value is string[]=>value!==null)
}
const clock = new Intl.DateTimeFormat(undefined,{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false})
const calendar = new Intl.DateTimeFormat(undefined,{month:"short",day:"numeric",year:"numeric"})
function LogTime({value}:{value:string}) {
  const instant=parseDateTime(value)
  return Number.isFinite(instant) ? <time className="discovery-log-time" dateTime={new Date(instant).toISOString()} title={value}>
    <strong>{clock.format(instant)}</strong><small>{calendar.format(instant)}</small>
  </time> : <span className="discovery-log-time">{value || "Time unavailable"}</span>
}
function CopyLogs({entries,label}:{entries:DiscoveryLog[];label:string}) {
  const [notice,setNotice] = useState("")
  const [failed,setFailed] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(entries.map(entry=>JSON.stringify(entry)).join("\n"))
      setNotice("Copied");setFailed(false)
    } catch {
      setNotice("Clipboard unavailable. Open an event and copy its diagnostic JSON manually.");setFailed(true)
    }
  }
  return <div className="discovery-log-copy">
    <Button type="button" size="sm" disabled={!entries.length} onClick={()=>void copy()}><ClipboardCopy aria-hidden="true"/>{label}</Button>
    {notice && <small role={failed?"alert":"status"}>{notice}</small>}
  </div>
}
function Row({entry,sources}:{entry:DiscoveryLog;sources:Record<string,string>}) {
  const level=severity(entry)
  const stats=measures(entry)
  return <details className="discovery-log-entry" data-level={level}>
    <summary className="discovery-log-row">
      <LogTime value={entry.time}/>
      <div className="discovery-log-identity"><strong>{eventName(entry)}</strong><small>{sourceLabel(entry,sources)}{entry.run!=null ? " · Run #"+entry.run : " · No run"}</small></div>
      <div className="discovery-log-severity"><Badge dot tone={levels[level].tone}>{levels[level].label}</Badge>{entry.status && <small>{statusName(entry)}</small>}</div>
      <div className="discovery-log-measures">{stats.length ? stats.map(([value,label])=><span key={label}><b>{value}</b> {label}</span>) : <span className="discovery-log-empty-metric">—</span>}</div>
      <ChevronDown aria-hidden="true" className="discovery-log-chevron" size={16}/>
    </summary>
    <div className="discovery-log-detail">
      <div className="discovery-log-detail-head"><strong>Raw diagnostic event</strong><CopyLogs entries={[entry]} label="Copy event"/></div>
      <pre>{JSON.stringify(entry,null,2)}</pre>
      <small>Exact event metadata, as stored locally.</small>
    </div>
  </details>
}
export function DiscoveryLogs({sources}:{sources:Record<string,string>}) {
  const [open,setOpen]=useState(false)
  const [source,setSource]=useState("")
  const [level,setLevel]=useState("")
  const [needle,setNeedle]=useState("")
  const [page,setPage]=useState(1)
  const logs=useQuery({
    queryKey:["discovery","logs",source],
    queryFn:()=>discover<LogResponse>("/logs?"+new URLSearchParams({...(source?{source}:{}),limit:String(LIMIT)})),
    enabled:open,refetchInterval:open?5000:false,retry:false,
  })
  const entries=logs.data?.entries
  const summary=useMemo(()=>{
    const counts={info:0,success:0,warning:0,error:0}
    const tokens=needle.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean)
    const filtered=(entries??[]).filter(entry=>{
      const kind=severity(entry)
      counts[kind]++
      if(level && kind!==level) return false
      const text=[eventName(entry),entry.event,sourceLabel(entry,sources),entry.source,statusName(entry),entry.status,
        levels[kind].label,entry.run!=null?"run #"+entry.run+" "+entry.run:"",entry.time].join(" ").toLocaleLowerCase()
      return tokens.every(token=>text.includes(token))
    })
    return {counts,filtered}
  },[entries,level,needle,sources])
  const pages=Math.max(1,Math.ceil(summary.filtered.length/PAGE_SIZE))
  const currentPage=Math.min(page,pages)
  const visible=summary.filtered.slice((currentPage-1)*PAGE_SIZE,currentPage*PAGE_SIZE)
  return <Card className="panel discovery-logs">
    <SectionHeader title="Discovery logs" description="Local request diagnostics · newest first"
      action={<Button aria-expanded={open} aria-controls="discovery-log-content" onClick={()=>setOpen(!open)}>{open?"Hide logs":"View logs"}</Button>}/>
    {open && <section id="discovery-log-content" className="discovery-log-content" aria-label="Discovery log events">
      <div className="discovery-log-controls">
        <label>Log source<NativeSelect value={source} onChange={e=>{setSource(e.target.value);setPage(1)}}>
          <NativeSelectOption value="">All sources</NativeSelectOption>
          {Object.entries(sources).map(([key,name])=><NativeSelectOption key={key} value={key}>{name}</NativeSelectOption>)}
        </NativeSelect></label>
        <label>Severity<NativeSelect value={level} onChange={e=>{setLevel(e.target.value);setPage(1)}}>
          <NativeSelectOption value="">All levels</NativeSelectOption>
          {Object.entries(levels).map(([key,value])=><NativeSelectOption key={key} value={key}>{value.label}</NativeSelectOption>)}
        </NativeSelect></label>
        <label className="discovery-log-search">Find event, status or run<div><Search aria-hidden="true" size={16}/><Input type="search" placeholder="e.g. rate limit, run #7" value={needle}
          onChange={e=>{setNeedle(e.target.value);setPage(1)}}/></div></label>
        <Button size="sm" disabled={logs.isFetching} onClick={()=>void logs.refetch()}><RefreshCw aria-hidden="true"/>{logs.isFetching?"Refreshing…":"Refresh logs"}</Button>
      </div>
      {logs.error && <p role="alert">{logs.error instanceof ProfileError && logs.error.status===401?<Link to="/profile">Unlock My profile to view discovery logs →</Link>:logs.error.message}</p>}
      {!logs.data && !logs.error && <Skeleton label="Loading discovery logs"/>}
      {logs.data && <>
        <div className="discovery-log-overview">
          <div className="discovery-log-counts">
            {(["error","warning","success","info"] as const).map(key=><Badge key={key} tone={levels[key].tone}>{summary.counts[key]} {key==="success" && summary.counts[key]!==1?"successes":levels[key].label.toLowerCase()+(key!=="info"&&summary.counts[key]!==1?"s":"")}</Badge>)}
          </div>
          <small>Storage cap: {Math.round(logs.data.cap_bytes/1000000)} MB · 5 rotating files</small>
        </div>
        {!logs.data.available ? <EmptyState icon={FileText} title="Discovery logs are unavailable" description="Refresh or check the private workspace file permissions."/> :
          !entries?.length ? <EmptyState icon={FileText} title="No events recorded yet" description="Request events appear here when a search or source runs."/> :
          <>
            <div className="discovery-log-list-head">
              <div><strong>{summary.filtered.length} of {entries.length} recent events</strong><small>Latest {LIMIT} per source selection · local time · auto-refresh while open</small></div>
              <CopyLogs key={source+"|"+level+"|"+needle} entries={summary.filtered} label="Copy filtered logs"/>
            </div>
            {visible.length ? <div className="discovery-log-list" role="region" aria-label="Recent event list" tabIndex={0}>
              <div className="discovery-log-head" aria-hidden="true"><span>Time</span><span>Event / source</span><span>Status</span><span>Metrics</span><span/></div>
              {visible.map(entry=><Row key={[entry.time,entry.event,entry.source,entry.run].join("|")} entry={entry} sources={sources}/>)}
            </div> : <EmptyState icon={Search} title="No matching events" description="Filters apply to recent loaded events, not archived log files."
              action={<Button size="sm" onClick={()=>{setLevel("");setNeedle("");setSource("");setPage(1)}}>Reset filters</Button>}/>}
            {pages>1 && <div className="discovery-log-pagination"><Button size="sm" disabled={currentPage===1} onClick={()=>setPage(currentPage-1)}><ChevronLeft aria-hidden="true"/>Previous</Button>
              <span>Page {currentPage} of {pages}</span><Button size="sm" disabled={currentPage===pages} onClick={()=>setPage(currentPage+1)}>Next<ChevronRight aria-hidden="true"/></Button></div>}
          </>}
      </>}
    </section>}
  </Card>
}
