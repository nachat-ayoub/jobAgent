import { useEffect } from "react"
import { useLocation } from "react-router-dom"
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
  ["appearance","Appearance"], ["startup","Startup"], ["communications","Communications"],
  ["calendar","Calendar"], ["discord","Notifications"], ["ai","CV generation"],
  ["ollama","Local models"], ["codex","Codex CLI"],
] as const

export function Settings(props: ComponentProps<typeof AppearanceSettings>) {
  const {hash} = useLocation()
  // Direct deep links can arrive before this lazy page is mounted.
  useEffect(() => {
    if (sections.some(([id])=>hash === "#settings-" + id)) {
      document.getElementById(hash.slice(1))?.scrollIntoView?.()
    }
  }, [hash])
  return <div className="settings-layout profile">
    <nav className="settings-nav" aria-label="Settings sections"><h2>Settings</h2>
      {sections.map(([id,label])=><a key={id} href={"#settings-" + id}>{label}</a>)}
    </nav>
    <section className="settings-content">
      <section id="settings-appearance"><AppearanceSettings {...props}/></section>
      <section id="settings-startup"><StartupSettings/></section>
      <section id="settings-communications"><GmailSettings/></section>
      <section id="settings-calendar"><CalendarSettingsCard/></section>
      <section id="settings-discord"><DiscordSettingsCard/></section>
      <section id="settings-ai"><Agent settings/></section>
      <section id="settings-ollama"><OllamaSetup/></section>
      <section id="settings-codex"><CodexSetup/></section>
    </section>
  </div>
}
