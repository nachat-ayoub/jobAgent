import { useCallback, useEffect, useState } from "react"
import type { QueryClient } from "@tanstack/react-query"

export type LiveNotice = {id:number; title:string; detail:string; tone:"success"|"warning"|"danger"|"info"; path:string; action:string}
type Notice = Omit<LiveNotice,"id">
type EventSpec = {keys: readonly (readonly string[])[]; notice?: Notice}
const discoveryKeys = [["discovery","runs"],["discovery","jobs"],["discovery","stats"],["discovery","sources"],["automation"]] as const
const analysisKeys = [["discovery","jobs"],["discovery","detail"],["discovery","stats"],["automation"]] as const
const allLiveKeys = [...discoveryKeys,...analysisKeys,["applications"],["gmail"],["calendar"],["discord"],["profile"]] as const
const discoveryNotice = (title:string, detail:string, tone:Notice["tone"]):Notice => ({title,detail,tone,path:"/discovery#search-history",action:"View latest search report"})
const agentNotice = (title:string, detail:string, tone:Notice["tone"]):Notice => ({title,detail,tone,path:"/agent",action:"View agent"})
const settingsNotice = (title:string, detail:string):Notice => ({title,detail,tone:"danger",path:"/settings",action:"View settings"})
const specs: Record<string, EventSpec> = {
  "discovery.started": {keys:[["discovery","runs"],["automation"]]},
  "discovery.completed": {keys:discoveryKeys,notice:discoveryNotice("Search completed","The search finished. Review its results and source report.","success")},
  "discovery.partial": {keys:discoveryKeys,notice:discoveryNotice("Search finished with gaps","Some sources had errors or limits. Review the search report.","warning")},
  "discovery.failed": {keys:discoveryKeys,notice:discoveryNotice("Search failed","Review discovery history for source errors.","danger")},
  "discovery.paused": {keys:discoveryKeys,notice:discoveryNotice("Search paused","Completed results remain saved. Unfinished queries can resume when eligible.","warning")},
  "discovery.cancelled": {keys:discoveryKeys},
  "discovery.interrupted": {keys:discoveryKeys,notice:discoveryNotice("Search interrupted","Review saved progress before resuming.","warning")},
  "discovery.changed": {keys:[["discovery","jobs"],["discovery","detail"],["discovery","stats"]]},
  "applications.changed": {keys:[["applications"],["discovery","stats"],["discovery","jobs"],["automation"]]},
  "profile.changed": {keys:[["profile"],["discovery","config"],["discovery","stats"]]},
  "agent.changed": {keys:[["automation"]]},
}
const tasks = ["workflow","discovery","analysis","gmail","calendar","reminders","notifications","preparation"]
const outcomes = ["started","completed","partial","failed","cancelled","interrupted","skipped","previewed"]
for (const task of tasks) for (const outcome of outcomes) {
  const keys = task === "discovery" ? discoveryKeys : task === "analysis" ? analysisKeys :
    task === "workflow" ? [...discoveryKeys,...analysisKeys,["gmail"],["calendar"],["discord"]] :
    task === "gmail" ? [["automation"],["gmail"]] : task === "calendar" ? [["automation"],["calendar"]] : [["automation"]]
  const spec:EventSpec = {keys:outcome === "started" ? [["automation"]] : keys}
  // Discovery already has its own terminal event. Routine integration successes and dry runs stay quiet.
  if (task === "workflow" && outcome === "completed") spec.notice = agentNotice("Workflow completed","The agent finished its enabled steps. Review the activity and saved results.","success")
  if (task === "workflow" && outcome === "partial") spec.notice = agentNotice("Workflow partially completed","Some steps need more time or review. Open the agent history.","warning")
  if (task === "analysis" && outcome === "completed") spec.notice = agentNotice("Opportunity analysis completed","The analysis task finished. Review its outcome in the agent history.","success")
  if (outcome === "failed" && task !== "discovery") spec.notice = task === "gmail" ? settingsNotice("Gmail synchronization failed","Check the integration and agent history.") :
    task === "calendar" ? settingsNotice("Calendar synchronization failed","Check the integration and agent history.") :
    agentNotice("Agent task failed","Review the agent history for the affected step.","danger")
  specs[`agent.${task}.${outcome}`] = spec
}

type Packet = {type:"activity"; latest:number|null; events?:{id:number;code:string}[]; truncated?:boolean}
function parsePacket(raw:unknown): Packet|null {
  if (typeof raw !== "string") return null
  try {
    const value = JSON.parse(raw) as Partial<Packet>
    if (value?.type !== "activity" || !(value.latest === null || (Number.isSafeInteger(value.latest) && (value.latest ?? 0) > 0))) return null
    if (value.events !== undefined && !Array.isArray(value.events)) return null
    if (value.truncated !== undefined && typeof value.truncated !== "boolean") return null
    return value as Packet
  } catch {return null}
}

function invalidate(client:QueryClient, groups:readonly (readonly string[])[]) {
  const keys = new Map(groups.map(key => [JSON.stringify(key),key]))
  for (const key of keys.values()) void client.invalidateQueries({queryKey:key})
}

/** One socket for the whole workspace. Initial/reconnect snapshots never create historical toasts. */
export function useLiveUpdates(client:QueryClient) {
  const [notices,setNotices] = useState<LiveNotice[]>([])
  const dismiss = useCallback((id:number) => setNotices(current => current.filter(notice => notice.id !== id)),[])
  useEffect(() => {
    let closed = false, timer:ReturnType<typeof setTimeout>|undefined, socket:WebSocket|undefined
    let last:number|null|undefined
    const lastNotified = new Map<string,number>()
    function connect() {
      if (closed) return
      const protocol = location.protocol === "https:" ? "wss:" : "ws:"
      let baseline = true
      const connection = new WebSocket(protocol + "//" + location.host + "/api/events")
      socket = connection
      connection.onmessage = event => {
        if (closed || socket !== connection) return
        const packet = parsePacket(event.data)
        if (!packet) return
        if (baseline) {
          baseline = false
          if (last !== undefined && last !== packet.latest) invalidate(client,[["activity"],...allLiveKeys])
          last = packet.latest
          return
        }
        if (packet.latest === null || (last != null && packet.latest < last)) {
          if (packet.latest !== last) invalidate(client,[["activity"],...allLiveKeys])
          last = packet.latest
          return
        }
        if (last === packet.latest) return
        const prior = last ?? 0
        last = packet.latest
        const groups:(readonly string[])[] = [["activity"]]
        if (packet.truncated || packet.events === undefined) groups.push(...allLiveKeys)
        const incoming:LiveNotice[] = []
        // A workflow-completed event in the same batch already explains its successful discovery step.
        const workflowCompleted = packet.events?.some(item=>item?.code === "agent.workflow.completed" &&
          Number.isSafeInteger(item.id) && item.id > prior && item.id <= packet.latest!) ?? false
        // Server only sends fixed event codes. Validate ids and ignore unknown codes.
        for (const item of (packet.events ?? []).slice(0,64)) {
          if (!item || !Number.isSafeInteger(item.id) || item.id <= prior || item.id > packet.latest ||
            typeof item.code !== "string" || !Object.hasOwn(specs,item.code)) continue
          const spec = specs[item.code]
          groups.push(...spec.keys)
          if (!spec.notice || (workflowCompleted && item.code === "discovery.completed")) continue
          const signature = spec.notice.title
          // Coalesce repeated provider/task failures or multiple identical outcomes in a short burst.
          const at = Date.now()
          if (at - (lastNotified.get(signature) ?? -Infinity) < 30_000) continue
          lastNotified.set(signature,at)
          incoming.push({id:item.id,...spec.notice})
        }
        invalidate(client,groups)
        if (incoming.length) setNotices(current => [...current.filter(item=>!incoming.some(next=>next.title === item.title)),...incoming].slice(-3))
      }
      connection.onclose = () => {
        if (!closed && socket === connection) timer = setTimeout(connect,10_000)
      }
    }
    connect()
    return () => {closed = true; clearTimeout(timer); socket?.close()}
  },[client])
  return {notices,dismiss}
}
