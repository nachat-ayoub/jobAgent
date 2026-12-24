import { IntegrationKey } from "@/components/IntegrationKey"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { profileRequest, ProfileError } from "@/lib/profile"

type Status = {
  token_configured: boolean
  connected: boolean
  user_id: string | null
  guild_id: string | null
  enabled: boolean
  minimum_score: number
  notifications: string[]
  categories: Record<string, string>
  error: string | null
  deliveries: Record<string, number>
}

async function discord<T>(path: string, body?: unknown): Promise<T> {
  const response = await profileRequest("/discord" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })
  return response.json()
}

function Failure({ error }: { error: Error }) {
  return <p role="alert">{error instanceof ProfileError && error.status === 401
    ? <Link to="/profile">Unlock My profile</Link> : error.message}</p>
}

function Preferences({ status }: { status: Status }) {
  const [user, setUser] = useState(status.user_id ?? "")
  const [guild, setGuild] = useState(status.guild_id ?? "")
  const [enabled, enable] = useState(status.enabled)
  const [score, setScore] = useState(status.minimum_score)
  const [selected, select] = useState(status.notifications)
  const cache = useQueryClient()
  const save = useMutation({
    mutationFn: () => discord("/settings", {
      user_id: user, guild_id: guild, enabled, minimum_score: score, notifications: selected,
    }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["discord"] }),
  })
  const test = useMutation({
    mutationFn: () => discord<{ state: string; error?: string }>("/test", {}),
    onSettled: () => cache.invalidateQueries({ queryKey: ["discord"] }),
  })
  const draftChanged = status.user_id !== user || status.guild_id !== guild || status.enabled !== enabled ||
    status.minimum_score !== score || status.notifications.join() !== selected.join()
  return <>
    <p>{status.connected ? "Bot connected" : status.enabled ? "Waiting for the bot connection" : "Bot disabled"}</p>
    <IntegrationKey service="discord" blocked={status.enabled}/>
    <form onSubmit={(event) => {
      event.preventDefault()
      if (enabled && (!status.enabled || status.user_id !== user || status.guild_id !== guild) &&
          !window.confirm("Enable Discord commands and private notifications for this server owner?")) return
      save.mutate()
    }}>
      <div className="discovery-fields">
        <label>Your Discord user ID<Input required inputMode="numeric" pattern="[1-9][0-9]{16,19}" maxLength={20} value={user}
          onChange={(e) => setUser(e.target.value)} /></label>
        <label>Private Discord server ID<Input required inputMode="numeric" pattern="[1-9][0-9]{16,19}" maxLength={20} value={guild}
          onChange={(e) => setGuild(e.target.value)} /></label>
        <label>High-match threshold<Input type="number" required min={1} max={100} value={score} onChange={(e) => setScore(Number(e.target.value))} /></label>
      </div>
      <label><input type="checkbox" checked={enabled} onChange={(e) => enable(e.target.checked)} /> Enable Discord bot and notifications</label>
      <fieldset>
        <legend>Notifications</legend>
        {Object.entries(status.categories).map(([key, label]) => <label key={key}>
          <input type="checkbox" checked={selected.includes(key)} onChange={(e) => select(e.target.checked
            ? [...selected, key] : selected.filter((item) => item !== key))} /> {label}
        </label>)}
      </fieldset>
      <div className="profile-actions">
        <Button disabled={save.isPending || !user || !guild || (enabled && !status.token_configured)}>Save Discord settings</Button>
        <Button type="button" disabled={test.isPending || draftChanged || !status.user_id || !status.guild_id || !status.token_configured}
          onClick={() => { if (window.confirm("Send a test notification to the Discord server owner’s private direct messages?")) test.mutate() }}>
          Send test notification
        </Button>
      </div>
    </form>
    {save.isSuccess && <p>Discord settings saved.</p>}
    {save.error && <Failure error={save.error} />}
    {test.error && <Failure error={test.error} />}
    {test.data?.state === "sent" && <p>Test notification delivered.</p>}
    {test.data && test.data.state !== "sent" && <p role="alert">{test.data.error || "Test delivery " + test.data.state}</p>}
    {status.error && <p role="alert">{status.error}</p>}
    {Object.entries(status.deliveries).some(([, count]) => count > 0) && <p>
      {Object.entries(status.deliveries).map(([state, count]) => count + " " + state).join(" · ")}
    </p>}
  </>
}

export function DiscordSettingsCard() {
  const status = useQuery({
    queryKey: ["discord", "status"], queryFn: () => discord<Status>("/status"), retry: false, refetchInterval: 15000,
  })
  return <Card className="panel profile">
    <h2>Discord bot</h2>
    <p>Use your own private server. The server is only for authorization. Notifications and slash commands work in your private Discord direct messages. Opportunity buttons can show details, shortlist or dismiss local listings. They never submit applications or send recruiter emails.</p>
    {status.error && <Failure error={status.error} />}
    {status.data && <Preferences status={status.data} />}
  </Card>
}
