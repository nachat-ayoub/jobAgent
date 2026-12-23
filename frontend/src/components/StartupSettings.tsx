import { useId, useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Badge, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { ProfileError, profileRequest } from "@/lib/profile"
import "./startup-settings.css"

type StartupStatus = { available: boolean; enabled: boolean | null; message: string | null }
const queryKey = ["settings", "autostart"] as const

export function StartupSettings() {
  const description = useId()
  const client = useQueryClient()
  const [success, setSuccess] = useState("")
  const query = useQuery({
    queryKey,
    queryFn: async (): Promise<StartupStatus> => (await profileRequest("/settings/autostart")).json(),
    retry: false, gcTime: 0,
  })
  const mutation = useMutation({
    mutationFn: async (enabled: boolean): Promise<StartupStatus> => (await profileRequest("/settings/autostart", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }),
    })).json(),
    onSuccess: (status) => {
      client.setQueryData(queryKey, status)
      setSuccess(status.enabled ? "Automatic startup enabled." : "Automatic startup disabled.")
    },
    onError: () => { void query.refetch() },
  })
  const status = query.data
  const controlled = status?.available && status.enabled !== null && !query.isError
  function toggle() {
    if (!controlled || !status || mutation.isPending || query.isFetching) return
    const enabled = !status.enabled
    if (!window.confirm(enabled
      ? "Start JobAgent automatically when your Linux user session starts? This will not start or restart the currently running service."
      : "Stop JobAgent from starting automatically at future Linux logins? The currently running service will stay running.")) return
    setSuccess("")
    mutation.mutate(enabled)
  }
  return <Card className="panel startup-settings">
    <SectionHeader title="Startup" description="Control how your local JobAgent service starts." action={
      controlled ? <Badge dot tone={status.enabled ? "success" : "neutral"}>{status.enabled ? "Enabled" : "Disabled"}</Badge>
        : query.isPending ? undefined : <Badge tone="warning">Unavailable</Badge>
    }/>
    {query.isPending ? <Skeleton label="Checking startup setting"/> : <>
      <div className="startup-setting-row">
        <div>
          <h3>Start JobAgent at login</h3>
          <p id={description}>Automatically start the background service when your Linux user session starts. This never changes the currently running service, opens your browser, or enables agent schedules.</p>
        </div>
        <button type="button" className="startup-switch" role="switch" aria-label="Start JobAgent at login"
          aria-describedby={description} aria-checked={controlled ? !!status.enabled : false}
          disabled={!controlled || mutation.isPending || query.isFetching}
          onClick={toggle}><span aria-hidden="true"/></button>
      </div>
      {query.isError && <p role="alert">{query.error instanceof ProfileError && query.error.status === 401
        ? <Link to="/profile">Unlock My profile to manage startup.</Link>
        : query.error.message}</p>}
      {!query.isError && !controlled && <p role="status">{status?.message ?? "Startup status unavailable."}</p>}
      {mutation.error && <p role="alert">{mutation.error.message}</p>}
      {success && <p role="status">{success}</p>}
      <div className="startup-controls">
        <p>Startup is per Linux user. Starting before login requires a separately configured systemd user manager; JobAgent never changes lingering or system-wide settings.</p>
        <Button variant="outline" size="sm" disabled={query.isFetching || mutation.isPending} onClick={() => { setSuccess(""); mutation.reset(); void query.refetch() }}>
          Refresh status
        </Button>
      </div>
    </>}
  </Card>
}
