import { useEffect, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Copy, Download, RefreshCw, Terminal } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge, SectionHeader } from "@/components/ui/workspace"
import { discover } from "@/lib/discovery"
import { ProfileError } from "@/lib/profile"
import "./codex-setup.css"

type SetupStatus = {
  connection: "missing" | "unsupported" | "unreadable" | "login_required" | "unsafe_auth" | "ready" | "busy"
  supported_version: string
  installed_version?: string | null
  node_version?: string | null
  npm_version?: string | null
  requires_node?: boolean
  custom_override?: boolean
  managed_exists?: boolean
  can_install: boolean
  login_command?: string | null
  installing: boolean
  stage?: string | null
  elapsed_seconds: number
  install_error?: string | null
}
type UpdateStatus = { latest_version: string; supported_version: string; newer_release: boolean }
const labels: Record<SetupStatus["connection"], string> = {
  missing: "CLI not found", unsupported: "Version unsupported", unreadable: "CLI could not start",
  login_required: "ChatGPT sign-in needed", unsafe_auth: "Check login file permissions",
  ready: "Signed in", busy: "Busy",
}

function Failure({ error }: { error: Error }) {
  return <p role="alert">{error instanceof ProfileError && error.status === 401
    ? <Link to="/profile">Unlock My profile to configure Codex CLI.</Link> : error.message}</p>
}

export function CodexSetup() {
  const client = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const [copyMessage, setCopyMessage] = useState("")
  const command = useRef<HTMLTextAreaElement>(null)
  const wasInstalling = useRef(false)
  const refreshRequested = useRef(false)
  const query = useQuery({
    queryKey: ["discovery", "codex-setup"],
    queryFn: () => {
      const refresh = refreshRequested.current
      refreshRequested.current = false
      return discover<SetupStatus>("/agent/codex/setup" + (refresh ? "?refresh=true" : ""))
    },
    retry: false,
    refetchOnWindowFocus: false,
    refetchInterval: q => q.state.data?.installing ? 1000 : false,
  })
  const updates = useMutation({ mutationFn: () => discover<UpdateStatus>("/agent/codex/updates") })
  const install = useMutation({
    mutationFn: (version: string) => discover("/agent/codex/install", { confirm: true, version }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["discovery", "codex-setup"] })
      await client.invalidateQueries({ queryKey: ["discovery", "agent"] })
    },
  })
  const data = query.data
  useEffect(() => {
    if (wasInstalling.current && !data?.installing && data) {
      void client.invalidateQueries({ queryKey: ["discovery", "agent"] })
    }
    wasInstalling.current = !!data?.installing
  }, [data, client])
  function refresh() {
    refreshRequested.current = true
    void query.refetch().then(() => client.invalidateQueries({ queryKey: ["discovery", "agent"] }))
  }
  async function copyCommand() {
    if (!data?.login_command) return
    try {
      await navigator.clipboard.writeText(data.login_command)
      setCopyMessage("Command copied. Paste it into your own terminal.")
    } catch {
      command.current?.focus()
      command.current?.select()
      setCopyMessage("Clipboard unavailable. The terminal command is selected; copy it manually.")
    }
  }
  const installing = install.isPending || data?.installing
  const canInstall = data?.can_install && !installing
  const installLabel = data?.installed_version ? "Install supported version" : "Install Codex CLI"
  return <Card className="panel profile codex-setup">
    <SectionHeader title="Codex CLI setup" description="Optional ChatGPT-backed CV generation. Setup and status checks do not run inference."
      action={data && <Badge dot tone={data.connection === "ready" ? "success" : data.connection === "busy" ? "info" : "warning"}>
        {labels[data.connection] ?? "Checking"}
      </Badge>}/>
    {query.isPending && <p>Checking the local CLI and Node/npm…</p>}
    {query.error && <Failure error={query.error}/>}
    {data && <>
      {data.connection !== "busy" && <div className="codex-setup-facts">
        <div><small>Installed CLI</small><strong>{data.installed_version ?? "Not detected"}</strong></div>
        <div><small>Supported CLI</small><strong>{data.supported_version}</strong></div>
        <div><small>Node / npm</small><strong>{data.node_version ?? "Not detected"} / {data.npm_version ?? "Not detected"}</strong></div>
      </div>}
      {data.connection === "ready" && <p>Signed in with ChatGPT using the dedicated local login. Model access and remaining allowance are not verified by this check. Selecting a CV provider does not start a generation.</p>}
      {data.connection === "missing" && <p>JobAgent cannot find the CLI. Install its compatible release into a separate user-space directory, without changing your normal Codex installation.</p>}
      {(data.connection === "unsupported" || data.connection === "unreadable") && <p>The detected CLI is not usable by JobAgent. The exact supported release is required because its security flags have been validated. A separate install never overwrites the original CLI.</p>}
      {data.requires_node && <p>Install Node.js 24 or later and npm yourself, ensure both are on the JobAgent service PATH, then refresh status. JobAgent does not install system dependencies.</p>}
      {!data.requires_node && !data.npm_version && data.connection !== "busy" && <p>npm is not detected on the service PATH. Install it locally and refresh before using the installer.</p>}
      {data.custom_override && data.connection !== "ready" && <p>A custom <code>JOBAGENT_CODEX_BIN</code> is configured. JobAgent preserves it. To use the dedicated installer, remove the custom override or use the documented dedicated path, then restart the service.</p>}
      {data.managed_exists && (data.connection === "missing" || data.connection === "unreadable" || data.connection === "unsupported") && !data.custom_override &&
        <p>The dedicated version directory already exists. For safety it will not be replaced automatically. Check the local setup instructions before repairing it.</p>}
      {installing && <div className="codex-setup-progress" role="status">
        <strong>{data.stage ?? "Starting installation"}</strong>
        <progress aria-label="Codex CLI installation progress"/>
        <small>Elapsed {Math.floor((data.elapsed_seconds ?? 0) / 60)}m {(data.elapsed_seconds ?? 0) % 60}s · npm does not expose reliable remaining time. Download and verification may take a few minutes.</small>
      </div>}
      {!installing && data.install_error && <p role="alert">{data.install_error}</p>}
      {!installing && data.stage === "Installation complete" && <p role="status">Supported Codex CLI installed. Check the sign-in status below.</p>}
      {data.connection === "busy" && !installing && <p>Wait for the current CV or setup operation, then refresh status.</p>}
      <div className="toolbar">
        <Button type="button" disabled={query.isFetching || !!installing} onClick={refresh}><RefreshCw size={16} aria-hidden="true"/> Refresh status</Button>
        <Button type="button" disabled={updates.isPending || !!installing} onClick={() => updates.mutate()}>
          {updates.isPending ? "Checking registry…" : "Check for updates"}
        </Button>
        {canInstall && <Button type="button" variant="default" onClick={() => setConfirming(true)}><Download size={16} aria-hidden="true"/>{installLabel}</Button>}
      </div>
      {updates.data && <p role="status">Latest stable registry release: {updates.data.latest_version}.
        {updates.data.newer_release
          ? " Newer than JobAgent's validated version. Updating to it is blocked until the adapter's security switches are verified."
          : " No newer stable release than JobAgent's supported version."}</p>}
      {updates.error && <Failure error={updates.error}/>}
      {install.error && <Failure error={install.error}/>}
      {confirming && canInstall && <div className="codex-setup-confirm" role="group" aria-label="Confirm Codex CLI installation">
        <strong>Install Codex CLI {data.supported_version}?</strong>
        <p>Downloads the official pinned npm package into JobAgent’s owner-only user-space directory. It does not change your normal CLI, run an AI model, use Codex allowance, or sign in for you.</p>
        <div className="toolbar">
          <Button type="button" onClick={() => setConfirming(false)}>Cancel</Button>
          <Button type="button" variant="default" onClick={() => { setConfirming(false); install.mutate(data.supported_version) }}>Confirm install {data.supported_version}</Button>
        </div>
      </div>}
      {data.connection === "unsafe_auth" && <p role="alert">The dedicated login path must be an owner-only directory and auth.json an owner-only regular file, not a symlink. Correct its permissions or use the documented setup. Do not copy token contents into JobAgent.</p>}
      {(data.connection === "ready" || data.connection === "login_required" || data.connection === "unsafe_auth") && data.login_command &&
        <details className="codex-terminal" open={data.connection !== "ready"}>
          <summary><Terminal size={16} aria-hidden="true"/> First-time terminal sign-in</summary>
          <p>Open your own terminal and run this command. Choose Sign in with ChatGPT and finish the browser authorization yourself. Do not paste a login key or token into the dashboard. Return here and refresh status.</p>
          <textarea ref={command} readOnly rows={10} aria-label="Codex terminal sign-in command" className="field-sizing-fixed resize-y" value={data.login_command}/>
          <Button type="button" onClick={() => void copyCommand()}><Copy size={16} aria-hidden="true"/> Copy sign-in command</Button>
          {copyMessage && <p role="status">{copyMessage}</p>}
        </details>}
    </>}
  </Card>
}
