import { SourcePermissions } from "@/components/SourcePermissions"
import { IntegrationKey } from "@/components/IntegrationKey"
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
  ["appearance","Appearance"], ["startup","Startup"], ["discovery","Discovery APIs"], ["source-permissions","Source permissions"], ["communications","Communications"],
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
      <section tabIndex={-1} id="settings-discovery"><Card className="panel profile"><h2>Discovery APIs</h2><p>Optional search integrations. Add your own credentials securely, then select and test the sources in <Link className="underline" to="/discovery">Internship discovery</Link>.</p><IntegrationKey service="tavily"/><IntegrationKey service="jooble"/></Card></section>
      <section tabIndex={-1} id="settings-source-permissions"><SourcePermissions/></section>
      <section tabIndex={-1} id="settings-communications"><GmailSettings/></section>
      <section tabIndex={-1} id="settings-calendar"><CalendarSettingsCard/></section>
      <section tabIndex={-1} id="settings-discord"><DiscordSettingsCard/></section>
      <section tabIndex={-1} id="settings-ai"><Agent settings/></section>
      <section tabIndex={-1} id="settings-ollama"><OllamaSetup/></section>
      <section tabIndex={-1} id="settings-codex"><CodexSetup/></section>
    </section>
  </div>
}
