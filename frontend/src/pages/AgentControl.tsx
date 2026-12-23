import { DateTime } from "@/components/DateTime"
import { Agent } from "@/components/CVProvider"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useState, type ReactNode } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { Activity, CalendarClock, Zap } from "lucide-react"
import { Badge, DisclosureLabel, SectionHeader, Skeleton, Toast } from "@/components/ui/workspace"
import { discover, type Run } from "@/lib/discovery"
import { profileRequest, ProfileError } from "@/lib/profile"
import { agentStatus, type Policy } from "@/lib/automation"

const labels:Record<string,string> = {
  workflow:"Discovery workflow", discovery:"Internship discovery", analysis:"Opportunity analysis",
  preparation:"Package preparation", gmail:"Gmail synchronization", calendar:"Calendar synchronization",
  reminders:"Interview and deadline reminders", notifications:"Discord notifications",
}

export function AgentControl({ inference }: { inference?: ReactNode } = {}){
  const query=useQuery({queryKey:["automation"],queryFn:agentStatus,refetchInterval:q => q.state.error instanceof ProfileError && q.state.error.status === 401 ? false : q.state.data?.history.some(r=>r.status==="running"||r.status==="queued") ? 5000 : 15000,retry:false,gcTime:0})
  const [draft,setDraft]=useState<Policy|null>(null)
  const [task,setTask]=useState("workflow")
  const [pending,setPending]=useState(false)
  const [message,setMessage]=useState("")
  const [requestError,setRequestError]=useState(false)
  const data=query.data
  const active=data?.history.find(r=>r.status==="running"||r.status==="queued")
  const search=useQuery({queryKey:["discovery","runs",1],queryFn:()=>discover<Run[]>("/searches?page=1"),
    enabled:!!active && /discovery|workflow/.test(active.task),refetchInterval:2500,retry:false})
  const runningSearch=search.data?.find(run=>run.status==="running")
  if(!data) return <Card className="panel"><SectionHeader title="Agent controls" action={query.isError ? <Badge tone="warning" dot>Unavailable</Badge> : undefined}/>
    {query.isError ? query.error instanceof ProfileError && query.error.status === 401 ?
      <div><p>Your private workspace is locked. Unlock My profile to manage automation.</p><Button asChild><Link to="/profile">Unlock My profile</Link></Button></div> :
      <div><p role="alert">Could not load automation status. Check that JobAgent is running, then try again.</p><Button disabled={query.isFetching} onClick={()=>void query.refetch()}>Retry loading automation</Button></div>
      : <Skeleton label="Loading agent controls" />}</Card>
  const policy=draft??data.policy
  // The backend does not permit retired package preparation or disabled task
  // choices. A selection may become invalid after saving a changed policy.
  const availableTasks=Object.entries(labels).filter(([key])=>key==="workflow"||(key!=="preparation"&&data.policy.enabled_tasks.includes(key)))
  const selectedTask=availableTasks.some(([key])=>key===task)?task:"workflow"
  const commandBlocked=query.isError||pending
  const sharedReason=query.isError ? "Refresh automation status before running a task." :
    pending ? "Wait for the current request to finish." :
    active ? "Wait for the active run to finish, or cancel it under Agent state." :
    draft ? "Save or discard unsaved automation settings before running a task." :
    data.state==="paused" ? "Resume the agent under Agent state before running or previewing a task." : ""
  const runReason=sharedReason||(data.state!=="enabled"?"Start the agent under Agent state before running a task. A dry-run preview is available without enabling automation.":"")
  const next = data.schedules.filter(item => item.due != null).sort((a,b) => (a.due ?? 0) - (b.due ?? 0))[0]
  const last = data.schedules.filter(item => item.success != null).sort((a,b) => (b.success ?? 0) - (a.success ?? 0))[0]
  const agentState = query.isError ? "Offline" : active ? "Active" : data.state === "paused" ? "Paused" : data.state === "enabled" ? "Idle" : "Disabled"
  function set<K extends keyof Policy>(key:K,value:Policy[K]){setDraft({...policy,[key]:value})}
  async function post(path:string,body:unknown={}){
    setPending(true)
    setRequestError(false)
    try{
      await profileRequest("/agent/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})
      if(path==="policy")setDraft(null)
      setMessage(path==="policy"?"Settings saved.":"Request recorded.")
      await query.refetch()
    }catch(e){setRequestError(true);setMessage(e instanceof Error?e.message:"Request failed.")}
    finally{setPending(false)}
  }
  const toggle=(items:string[],key:string)=>items.includes(key)?items.filter(x=>x!==key):[...items,key]
  return <div className="profile agent-control">
    <Card className="panel agent-hero">
      <SectionHeader title="Agent controls" description={active?.step || "Discover, analyze, and review internships"} action={
        <Badge dot tone={agentState === "Active" || agentState === "Idle" ? "success" : agentState === "Paused" || agentState === "Offline" ? "warning" : "neutral"}>{agentState}</Badge>
      } />
      <div className="agent-summary">
        <div><span className="icon-tile"><Activity size={17} aria-hidden="true" /></span><small>Execution mode</small><strong>{data.policy.mode}</strong></div>
        <div><span className="icon-tile"><CalendarClock size={17} aria-hidden="true" /></span><small>Next scheduled task</small><strong>{next ? labels[next.task] : "None scheduled"}</strong>{next && <p><DateTime value={next.due != null ? next.due*1000 : null} timezone={policy.timezone} fallback="—" /></p>}</div>
        <div><span className="icon-tile"><Zap size={17} aria-hidden="true" /></span><small>Last successful execution</small><strong>{last ? labels[last.task] : "No scheduled runs completed"}</strong>{last && <p><DateTime value={last.success != null ? last.success*1000 : null} relative timezone={policy.timezone} fallback="—" /></p>}</div>
      </div>
      {runningSearch && <div className="search-progress"><p>{runningSearch.current ?? "Preparing search"}</p>
        <progress aria-label="Search queries processed" max={runningSearch.config.sources.length * (runningSearch.config.keywords?.length ?? 1) * (runningSearch.config.locations?.length ?? 1)}
          value={runningSearch.reports.filter(report => report.next_offset == null).length} />
        <p>{runningSearch.reports.filter(report => report.next_offset == null).length} queries processed</p>
      </div>}
      {query.isError && <div className="toolbar"><p role="alert">Automation status could not be refreshed.</p><Button disabled={query.isFetching} onClick={()=>void query.refetch()}>Retry loading automation</Button></div>}
      <div className="agent-control-bar">
      <section className="agent-command-section" aria-labelledby="agent-state-actions">
      <h3 id="agent-state-actions">Agent state</h3>
      <div className="toolbar">
        {data.state==="disabled"&&<Button variant="default" disabled={commandBlocked} onClick={()=>post("control/start")}>Start agent</Button>}
        {data.state==="enabled"&&<Button disabled={commandBlocked} onClick={()=>post("control/pause")}>Pause</Button>}
        {data.state==="paused"&&<Button variant="default" disabled={commandBlocked} onClick={()=>post("control/resume")}>Resume</Button>}
        {data.state!=="disabled"&&<Button disabled={commandBlocked} onClick={()=>{if(window.confirm("Disable agent schedules? You can start the agent again later.")) void post("control/disable")}}>Disable</Button>}
        {active&&<Button disabled={commandBlocked} onClick={()=>post("control/cancel")}>Cancel current run</Button>}
      </div>
      </section>
      <section className="agent-command-section" aria-labelledby="agent-task-actions">
      <h3 id="agent-task-actions">Run a task</h3>
      <div className="agent-run-actions">
      <label>Task to run<NativeSelect value={selectedTask} onChange={e=>setTask(e.target.value)}>{availableTasks.map(([k,v])=><NativeSelectOption key={k} value={k}>{v}</NativeSelectOption>)}</NativeSelect></label>
      <div className="toolbar"><Button variant="default" disabled={!!runReason} aria-describedby="agent-run-help" onClick={()=>post("run",{task:selectedTask})}>Run now</Button>
      <Button disabled={!!sharedReason} aria-describedby="agent-run-help" onClick={()=>post("run",{task:selectedTask,dry:true})}>Preview dry run</Button></div>
      </div>
      <p id="agent-run-help" role="status" className="text-muted-foreground text-sm mt-2">{runReason||"Run the selected task now, or preview what it would do without performing the actions."}</p>
      </section>
      </div>
      {message && (requestError ? <p role="alert">{message}</p> : <Toast dismiss={() => setMessage("")}>{message}</Toast>)}
      <div className="agent-overview-details">
      <div className="agent-overview-stats">
      <h3>Workspace activity</h3>
      <p>{data.totals.discovered} discovered · {data.totals.analyzed} analyzed · {data.totals.prepared} prepared · <Link to="/applications">{data.pending} packages for review</Link></p>
      <p><Link to="/inbox">{data.review.mail} messages for review</Link> · <Link to="/interviews">{data.review.calendar} local calendar changes</Link></p>
      {data.suggestions.length>0&&<><h3>Strong opportunities</h3><ul>{data.suggestions.map(j=><li key={j.id}><Link to={"/jobs/"+j.id}>{j.title} · {j.score}/100</Link></li>)}</ul></>}
      </div>
      <div className="agent-integrations">
      <h3>Integrations</h3>
      <div className="toolbar">{Object.entries(data.integrations).map(([k,v])=><Badge key={k} dot tone={v==="Authorized"||v==="Connected"?"success":v==="Configuration error"?"warning":"neutral"}>{k} · {v}</Badge>)}</div>
      <Link to="/settings">Integration permissions and notification preferences</Link>
      </div>
      </div>
    </Card>
    {inference && <div className="agent-inference">{inference}</div>}
    <Card className="panel agent-settings"><SectionHeader title="Automation settings" description="Choose how discovery, analysis and connected services run." />
      <form onSubmit={e=>{e.preventDefault();void post("policy",policy)}}>
      <section className="agent-settings-section" aria-labelledby="agent-general-settings">
      <h3 id="agent-general-settings">General settings</h3>
      <div className="agent-settings-fields"><label>Execution mode<NativeSelect value={policy.mode} onChange={e=>set("mode",e.target.value as Policy["mode"])}><NativeSelectOption value="manual">Manual</NativeSelectOption><NativeSelectOption value="assisted">Assisted</NativeSelectOption><NativeSelectOption value="autonomous">Autonomous discovery</NativeSelectOption></NativeSelect></label>
      <label>Timezone<Input required value={policy.timezone} onChange={e=>set("timezone",e.target.value)}/></label>
      {([["minimum_score","Minimum match score",0,100],["max_age","Maximum publication age (days)",1,365],["analysis_limit","Opportunities per analysis run",1,30]] as const).map(([k,v,min,max])=>
        <label key={k}>{v}<Input required type="number" min={min} max={max} value={policy[k]} onChange={e=>set(k,Number(e.target.value))}/></label>)}</div>
      </section>
      <section className="agent-settings-section" aria-labelledby="agent-saved-searches">
      <div className="agent-section-heading"><h3 id="agent-saved-searches">Saved searches</h3><Link to="/discovery">Manage search locations and sources</Link></div>
      <label><input type="checkbox" checked={!!policy.cross_location_fallback}
        onChange={event=>set("cross_location_fallback",event.target.checked)}/>Allow analysis outside selected locations</label>
      {data.presets.length===0&&<p>Save a search in Internship Discovery to enable scheduled discovery.</p>}
      <div className="agent-preset-grid">{data.presets.map(p=><label key={p.id}><input type="checkbox" checked={policy.presets.includes(p.id)} onChange={()=>set("presets",policy.presets.includes(p.id)?policy.presets.filter(i=>i!==p.id):[...policy.presets,p.id])}/>{p.name}</label>)}</div>
      </section>
      <section className="agent-settings-section" aria-labelledby="agent-schedules">
      <h3 id="agent-schedules">Schedules</h3><p>Times use {data.policy.timezone}. Manual mode runs on request.</p>
      <div className="schedule-grid">{data.schedules.map(s=><div className="schedule-card" key={s.task}><label className="schedule-card-title"><input type="checkbox" checked={policy.enabled_tasks.includes(s.task)} onChange={()=>set("enabled_tasks",toggle(policy.enabled_tasks,s.task))}/>{labels[s.task]}</label>
        <label>Interval in minutes<Input aria-label={`Interval in minutes · ${labels[s.task]}`} type="number" min={5} max={10080} required value={policy.intervals[s.task]} onChange={e=>set("intervals",{...policy.intervals,[s.task]:Number(e.target.value)})}/></label>
        <dl className="schedule-meta"><div><dt>Next</dt><dd><DateTime value={s.due != null ? s.due*1000 : null} timezone={data.policy.timezone} fallback="—" /></dd></div><div><dt>Last success</dt><dd><DateTime value={s.success != null ? s.success*1000 : null} relative timezone={data.policy.timezone} fallback="—" /></dd></div><div><dt>Retries</dt><dd>{s.retries}</dd></div></dl></div>)}</div>
      </section>
      <div className="agent-settings-footer"><p>{draft ? "Unsaved settings" : "Settings are up to date."}{draft && active && " Finish the current run to save."}</p>
      <div className="toolbar">{draft&&<Button variant="outline" type="button" disabled={pending} onClick={()=>setDraft(null)}>Discard unsaved changes</Button>}
      <Button variant="default" type="submit" disabled={!draft||commandBlocked||!!active}>Save automation settings</Button></div></div></form>
    </Card>
    <Card className="panel agent-execution-history"><SectionHeader title="Execution history" description="Review recent task outcomes and dry runs." />{data.history.length===0?<p>No workflow runs recorded.</p>:
      data.history.map(r=><details className="run-disclosure" key={r.id}>
        <summary><DisclosureLabel><strong>{labels[r.task]}{r.dry?" · Dry run":""}</strong><Badge tone={r.status === "completed" ? "success" : r.status === "failed" ? "danger" : "neutral"}>{r.status}</Badge><small><DateTime value={r.started*1000} relative timezone={data.policy.timezone} fallback="—" /></small></DisclosureLabel></summary>
        <div className="run-details"><p>{r.step} {r.detail}</p><small>{Object.entries(r.counts).map(([k,v])=>k.replaceAll("_"," ")+" "+v).join(" · ")}</small></div>
      </details>)}</Card>
  </div>
}

export function AgentPage(){ return <AgentControl inference={<Agent/>}/> }
