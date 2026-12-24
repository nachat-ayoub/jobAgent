import { LayoutDashboard, Search, ClipboardList, FileText, UserRound, Mail, CalendarClock, Bot, History, Settings, ArrowUpCircle } from "lucide-react"
export const modules = [
  {path:"/", title:"Overview", icon:LayoutDashboard, group:"Workspace", phase:1, detail:"Your internship search at a glance."},
  {path:"/discovery", title:"Internship discovery", icon:Search, group:"Workspace", phase:3, detail:"Find internships using your verified preferences and permitted job sources."},
  {path:"/applications", title:"Applications", icon:ClipboardList, group:"Workspace", phase:6, detail:"Track manual submissions, responses, and interviews."},
  {path:"/cv-studio", title:"CV studio", icon:FileText, group:"Workspace", phase:5, detail:"Generate and compare French and English CVs using your verified profile."},
  {path:"/profile", title:"My profile", icon:UserRound, group:"Workspace", phase:2, detail:"Manage your verified experience, preferences and application answers."},
  {path:"/inbox", title:"Inbox", icon:Mail, group:"Communications", phase:7, detail:"Review job alerts, recruiter replies and interview invitations."},
  {path:"/interviews", title:"Interviews", icon:CalendarClock, group:"Communications", phase:8, detail:"Review interview plans, recruiter invitations and technical test deadlines."},
  {path:"/agent", title:"AI agent", icon:Bot, group:"System", phase:9, detail:"Manage automation schedules, review workflow runs and monitor CV provider settings."},
  {path:"/activity", title:"Activity logs", icon:History, group:"System", phase:1, detail:"A chronological journal of workspace events."},
  {path:"/settings", title:"Settings", icon:Settings, group:"System", phase:7, detail:"Customize appearance and manage Gmail, Calendar, Discord and CV provider settings."}
]

export const updatePage = {path:"/updates", title:"Updates", icon:ArrowUpCircle, group:"System", phase:10, detail:"Check for new versions and securely update your local installation."}
