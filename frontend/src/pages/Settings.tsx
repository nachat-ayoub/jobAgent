import { Card } from "@/components/ui/card"
import { Link, Navigate, useLocation } from "react-router-dom"
import { SectionNavigation } from "@/components/SectionNavigation"
import { AppearanceSettings } from "@/components/AppearanceSettings"
import { StartupSettings } from "@/components/StartupSettings"
import { OllamaSetup } from "@/components/OllamaSetup"
import { CodexSetup } from "@/components/CodexSetup"
import { DiscordSettingsCard } from "@/pages/DiscordSettings"
import { CalendarSettingsCard } from "@/pages/Interviews"
import { GmailSettings } from "@/pages/Inbox"
import { Agent } from "@/components/CVProvider"
import type { ComponentProps } from "react"

const sections = [
  ["appearance","Appearance"], ["startup","Startup"], ["discovery","Job sources"], ["communications","Communications"],
  ["calendar","Calendar"], ["discord","Notifications"], ["ai","CV generation"],
  ["ollama","Local models"], ["codex","Codex CLI"],
] as const
const navigation = sections.map(([id,label]) => ["settings-" + id,label] as const)

export function Settings(props: ComponentProps<typeof AppearanceSettings>) {
  const location = useLocation()
  if (location.hash === "#settings-updates") return <Navigate to="/updates" replace/>
  return <div className="settings-layout profile">
    <SectionNavigation sections={navigation} label="Settings sections" className="settings-nav" title="Settings"/>
    <section className="settings-content">
      <section tabIndex={-1} id="settings-appearance"><AppearanceSettings {...props}/></section>
      <section tabIndex={-1} id="settings-startup"><StartupSettings/></section>
      <section tabIndex={-1} id="settings-discovery"><Card className="panel profile"><h2>Job sources</h2><p>Himalayas works without setup. LinkedIn, Indeed, Wellfound and Stagiaires.ma use a local SearXNG service to find public listings. Queries go to its search engines. Coverage varies.</p><p>With Docker running, use <code>./jobagent search-start</code> from the project folder. Stop it with <code>./jobagent search-stop</code>.</p><Link className="underline" to="/discovery">Choose sources in discovery →</Link></Card></section>
      <section tabIndex={-1} id="settings-communications"><GmailSettings/></section>
      <section tabIndex={-1} id="settings-calendar"><CalendarSettingsCard/></section>
      <section tabIndex={-1} id="settings-discord"><DiscordSettingsCard/></section>
      <section tabIndex={-1} id="settings-ai"><Agent settings/></section>
      <section tabIndex={-1} id="settings-ollama"><OllamaSetup/></section>
      <section tabIndex={-1} id="settings-codex"><CodexSetup/></section>
    </section>
  </div>
}
