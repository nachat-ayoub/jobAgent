import { useEffect, useState } from "react"
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import type { LiveNotice } from "@/lib/live-updates"

function NoticeCard({ notice, dismiss }: {notice:LiveNotice; dismiss:(id:number)=>void}) {
  const [hover,setHover] = useState(false), [focused,setFocused] = useState(false)
  useEffect(() => {
    // Errors and partial outcomes remain available until dismissed. Successful notices expire.
    if (notice.tone === "warning" || notice.tone === "danger" || hover || focused) return
    const timer = window.setTimeout(() => dismiss(notice.id),10_000)
    return () => window.clearTimeout(timer)
  },[notice.id,notice.tone,dismiss,hover,focused])
  const Icon = notice.tone === "success" ? CheckCircle2 : notice.tone === "danger" || notice.tone === "warning" ? AlertCircle : Info
  return <article className="live-notice" data-tone={notice.tone} onMouseEnter={()=>setHover(true)} onMouseLeave={()=>setHover(false)}
    onFocus={()=>setFocused(true)} onBlur={event=>{if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false)}}>
    <Icon className="live-notice-icon" size={20} aria-hidden="true"/>
    <div className="live-notice-copy">
      <div role={notice.tone === "danger" ? "alert" : "status"}><strong>{notice.title}</strong><p>{notice.detail}</p></div>
      <Link to={notice.path} onClick={()=>dismiss(notice.id)}>{notice.action}</Link>
    </div>
    <Button variant="ghost" size="icon-sm" aria-label={"Dismiss " + notice.title} onClick={()=>dismiss(notice.id)}><X aria-hidden="true"/></Button>
  </article>
}

export function LiveNotices({ notices, dismiss }: {notices:LiveNotice[]; dismiss:(id:number)=>void}) {
  return notices.length > 0 ? <section className="live-notice-stack" aria-label="Workspace notifications">
    {notices.map(notice=><NoticeCard key={notice.id} notice={notice} dismiss={dismiss}/>)}
  </section> : null
}
