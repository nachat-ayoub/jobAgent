import { Component, lazy, Suspense, type ReactNode, type ComponentProps } from "react"
import { Link } from "react-router-dom"
import { CircleHelp } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/workspace"
import { Dashboard } from "@/pages/Dashboard"
import type { modules } from "@/lib/modules"
import type { Settings as SettingsPage } from "@/pages/Settings"

// The overview is the normal first screen. Load other workflows only on navigation.
const Updates = lazy(()=>import("@/components/AppUpdate").then(m=>({default:m.AppUpdateSettings})))
const Settings = lazy(()=>import("@/pages/Settings").then(m=>({default:m.Settings})))
const Inbox = lazy(()=>import("@/pages/Inbox").then(m=>({default:m.Inbox})))
const Interviews = lazy(()=>import("@/pages/Interviews").then(m=>({default:m.Interviews})))
const Applications = lazy(()=>import("@/pages/Applications").then(m=>({default:m.Applications})))
const ApplicationDetails = lazy(()=>import("@/pages/Applications").then(m=>({default:m.ApplicationDetails})))
const CVStudio = lazy(()=>import("@/pages/CVStudio").then(m=>({default:m.CVStudio})))
const AgentPage = lazy(()=>import("@/pages/AgentControl").then(m=>({default:m.AgentPage})))
const Discovery = lazy(()=>import("@/pages/Discovery").then(m=>({default:m.Discovery})))
const JobDetails = lazy(()=>import("@/pages/Discovery").then(m=>({default:m.JobDetails})))
const Journal = lazy(()=>import("@/pages/Journal").then(m=>({default:m.Journal})))
const Profile = lazy(()=>import("@/pages/Profile").then(m=>({default:m.Profile})))

class RouteBoundary extends Component<{children:ReactNode},{failed:boolean}> {
  state = {failed:false}
  static getDerivedStateFromError() {return {failed:true}}
  render() {
    if (this.state.failed) return <Card className="panel">
      <h2>Page could not load</h2><p role="alert">Reload the dashboard to try again.</p>
      <Button onClick={()=>window.location.reload()}>Reload dashboard</Button>
    </Card>
    return this.props.children
  }
}

type Props = {
  pathname:string; search:string; page?: (typeof modules)[number]
  dashboard:ComponentProps<typeof Dashboard>
  appearance:ComponentProps<typeof SettingsPage>
}
function Page({pathname,search,page,dashboard,appearance}:Props) {
  switch(pathname) {
    case "/": return <Dashboard {...dashboard}/>
    case "/settings": return <Settings {...appearance}/>
    case "/updates": return <Updates/>
    case "/inbox": return <Inbox/>
    case "/interviews": return <Interviews/>
    case "/applications": return <Applications/>
    case "/cv-studio": return <CVStudio key={search}/>
    case "/agent": return <AgentPage/>
    case "/discovery": return <Discovery/>
    case "/activity": return <Journal/>
    case "/profile": return <Profile/>
  }
  if (/^\/applications\/\d+$/.test(pathname)) return <ApplicationDetails key={pathname} id={pathname.split("/")[2]}/>
  if (/^\/jobs\/\d+$/.test(pathname)) return <JobDetails key={pathname} id={pathname.split("/")[2]}/>
  return <Card className="panel placeholder">{page ? <page.icon size={32}/> : <CircleHelp/>}<h2>{page ? "Planned for Phase "+page.phase : "Unknown route"}</h2><Link to="/">Return to overview →</Link></Card>
}

export function WorkspaceRoutes(props:Props) {
  return <RouteBoundary key={props.pathname}>
    <Suspense fallback={<Card className="panel"><Skeleton label="Loading workspace page"/></Card>}>
      <Page {...props}/>
    </Suspense>
  </RouteBoundary>
}
