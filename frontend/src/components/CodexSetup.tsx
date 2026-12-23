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
  cli_path?: string | null
  node_version?: string | null
  npm_version?: string | null
  can_update_existing?: boolean
  update_blocker?: "not_npm" | "node" | "npm" | null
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
const npmLatest = "npm install -g @openai/codex@latest\ncodex --version"
const standaloneLatest = "curl -fsSL https://chatgpt.com/codex/install.sh | sh\ncodex --version"
function newer(a: string, b: string) {
  const x = a.split(".").map(Number), y = b.split(".").map(Number)
  return x[0] !== y[0] ? x[0] > y[0] : x[1] !== y[1] ? x[1] > y[1] : x[2] > y[2]
}
function Command({ label, value }: { label: string; value: string }) {
  const field = useRef<HTMLTextAreaElement>(null)
  const [message, setMessage] = useState("")
  async function copy() {
    try { await navigator.clipboard.writeText(value); setMessage("Copied. Run it in your terminal.") }
    catch { field.current?.focus(); field.current?.select(); setMessage("Clipboard unavailable. Command selected; copy manually.") }
  }
  return <div className="codex-command">
    <textarea ref={field} readOnly rows={Math.min(8, value.split("\n").length)} aria-label={label} value={value}/>
    <Button size="sm" type="button" onClick={() => void copy()}><Copy size={15} aria-hidden="true"/>Copy {label}</Button>
    {message && <p role="status">{message}</p>}
  </div>
}
function Failure({ error }: { error: Error }) {
  return <p role="alert">{error instanceof ProfileError && error.status === 401
    ? <Link to="/profile">Unlock My profile to configure Codex CLI.</Link> : error.message}</p>
}

export function CodexSetup() {
  const client = useQueryClient()
  const [confirming, setConfirming] = useState<string | null>(null)
  const wasInstalling = useRef(false)
  const refreshRequested = useRef(false)
  const query = useQuery({
    queryKey: ["discovery", "codex-setup"],
    queryFn: () => {
      const refresh = refreshRequested.current
      refreshRequested.current = false
      return discover<SetupStatus>("/agent/codex/setup" + (refresh ? "?refresh=true" : ""))
    },
    retry: false, refetchOnWindowFocus: false,
    refetchInterval: q => q.state.data?.installing ? 1000 : false,
  })
  const updates = useMutation({ mutationFn: () => discover<UpdateStatus>("/agent/codex/updates") })
  const update = useMutation({
    mutationFn: (version: string) => discover("/agent/codex/update", { confirm: true, version }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["discovery", "codex-setup"] })
      await client.invalidateQueries({ queryKey: ["discovery", "agent"] })
    },
  })
  const data = query.data
  useEffect(() => {
    if (wasInstalling.current && !data?.installing && data) void client.invalidateQueries({ queryKey: ["discovery", "agent"] })
    wasInstalling.current = !!data?.installing
  }, [data, client])
  function refresh() {
    refreshRequested.current = true
    setConfirming(null)
    void query.refetch().then(() => client.invalidateQueries({ queryKey: ["discovery", "agent"] }))
  }
  const busy = update.isPending || !!data?.installing || data?.connection === "busy"
  const installed = data?.installed_version
  const supported = data?.supported_version
  const latest = updates.data?.latest_version
  const targets = [...new Set([latest, supported])].filter((v): v is string => !!v && !!installed && newer(v, installed))
  const canDirect = !!data?.can_update_existing && !busy
  const directReason = data?.update_blocker === "node" ? "The Codex npm package requires Node.js 16+."
    : data?.update_blocker === "npm" ? "npm is not visible to the service."
    : "The running Codex executable is not a verified user-owned npm global installation."

  return <Card className="panel profile codex-setup">
    <SectionHeader title="Codex CLI" description="Manage your existing OpenAI Codex CLI. JobAgent does not need its own second installation."
      action={data && <Badge dot tone={data.connection === "ready" ? "success" : data.connection === "busy" ? "info" : "warning"}>{labels[data.connection] ?? "Checking"}</Badge>}/>
    {query.isPending && <p>Checking the local CLI…</p>}
    {query.error && <Failure error={query.error}/>}
    {data && <>
      {data.connection !== "busy" && <>
        <div className="codex-setup-facts">
          <div><small>Installed Codex CLI</small><strong>{installed ?? "Not detected"}</strong></div>
          <div><small>Latest published</small><strong>{latest ?? "Check for updates"}</strong></div>
          <div><small>Validated for CV generation</small><strong>{supported}</strong></div>
        </div>
        {data.cli_path && <p className="empty-copy">Detected executable: <code>{data.cli_path}</code></p>}
        <p>{data.connection === "ready" ? "Ready for explicit Codex CV requests."
          : data.connection === "missing" ? "Install Codex CLI on your computer, then return here and refresh."
          : data.connection === "unsupported" ? `Your installed Codex CLI is not the version currently validated for JobAgent CV generation (${supported}). You can update the normal CLI independently; CV generation remains unavailable on unvalidated versions.`
          : data.connection === "unreadable" ? "The detected CLI could not start. Check codex --version in your terminal."
          : "The CLI is installed. Complete the separate local ChatGPT sign-in below if required."}</p>
      </>}
      <div className="toolbar">
        <Button type="button" variant="default" disabled={updates.isPending || busy} onClick={() => updates.mutate()}>
          {updates.isPending ? "Checking registry…" : "Check for Codex CLI updates"}</Button>
        <Button type="button" disabled={query.isFetching || busy} onClick={refresh}><RefreshCw size={16} aria-hidden="true"/>Refresh status</Button>
      </div>
      {latest && installed && <p role="status">{newer(latest, installed) ? `Codex CLI ${latest} is available (installed ${installed}).` : "Your Codex CLI is up to date with the stable release."}</p>}
      {updates.error && <Failure error={updates.error}/>}
      {data.connection !== "busy" && targets.length > 0 && canDirect && <section className="codex-install-action">
        <div><strong>Update the existing Codex CLI</strong>
          <p>JobAgent detected a writable npm global installation. A confirmed update replaces that package in its existing location, not a new CLI.</p></div>
        <div className="toolbar">
          {targets.map(version => <Button key={version} type="button" variant={version === latest ? "default" : "outline"} disabled={!canDirect}
            onClick={() => setConfirming(version)}><Download size={16} aria-hidden="true"/>Update Codex CLI to {version}{version === supported ? " (CV compatible)" : ""}</Button>)}
        </div>
        {latest && latest !== supported && <p>Updating to {latest} will temporarily disable this app's Codex-assisted CV feature until that version is validated. Template and Ollama remain available.</p>}
      </section>}
      {confirming && canDirect && <div className="codex-setup-confirm" role="group" aria-label="Confirm Codex CLI update">
        <strong>Update your existing Codex CLI to {confirming}?</strong>
        <p>This changes the detected npm global package used by your other projects. It does not create a second installation, run inference, or change your login. {confirming !== supported ? "This version is not yet validated for JobAgent CV generation." : ""}</p>
        <div className="toolbar"><Button type="button" onClick={() => setConfirming(null)}>Cancel</Button>
          <Button type="button" variant="default" onClick={() => {const version=confirming;setConfirming(null);update.mutate(version)}}>Confirm update {confirming}</Button></div>
      </div>}
      {!busy && <details className="codex-terminal" open={!data.can_update_existing || data.connection === "missing"}>
        <summary><Terminal size={16} aria-hidden="true"/>Install or update Codex in your terminal</summary>
        {data.connection !== "missing" && !data.can_update_existing && <p>{directReason} Update in your terminal using the original installation method.</p>}
        <p>Finish any active Codex sessions first. These are the official Codex update commands. JobAgent never requests administrator access.</p>
        <div><h4>npm installation</h4><Command label="npm update command" value={npmLatest}/></div>
        {latest && latest !== supported && <p>Latest {latest} is not yet validated for JobAgent CV generation. Updating the CLI itself is fine; use template or Ollama until compatibility is verified.</p>}
        <details className="codex-terminal">
          <summary>Standalone Linux installer</summary>
          <p>Use this if you originally installed with the standalone script, or are installing for the first time. It does not require Node/npm. See the <a href="https://developers.openai.com/codex/cli" target="_blank" rel="noopener noreferrer">official instructions</a>.</p>
          <Command label="standalone installer command" value={standaloneLatest}/>
        </details>
        {supported && <details className="codex-terminal">
          <summary>Install the CV-compatible version ({supported}) instead</summary>
          <p>Use this only if you want the exact currently compatible npm version; it may downgrade a newer CLI.</p>
          <Command label="compatible npm command" value={`npm install -g @openai/codex@${supported}\ncodex --version`}/>
        </details>}
        <p>For npm, a working npm and Node 16+ are needed for the currently published package. Node 24 is a separate JobAgent development/build requirement, not a requirement to update Codex. After updating, run <code>codex --version</code> in your terminal and refresh here. If JobAgent sees a different executable, finish current work and restart the service from the correct environment or set <code>JOBAGENT_CODEX_BIN</code> to the actual executable in your private .env.</p>
        <Command label="CLI path check" value={"command -v codex\ncodex --version"}/>
      </details>}
      {busy && <div className="codex-install-progress" role="status"><strong>{data.stage ?? "Updating Codex CLI…"}</strong><progress aria-label="Codex CLI update progress"/><p>Elapsed {data.elapsed_seconds ?? 0}s. npm does not expose a reliable remaining time.</p></div>}
      {data.install_error && <p role="alert">{data.install_error}</p>}
      {update.error && <Failure error={update.error}/>}
      {data.connection === "unsafe_auth" && <p role="alert">The dedicated login path must be an owner-only directory and auth.json an owner-only regular file, not a symlink. Correct its permissions; never paste token contents into JobAgent.</p>}
      {data.login_command && <details className="codex-terminal" open={data.connection !== "ready"}>
        <summary><Terminal size={16} aria-hidden="true"/>ChatGPT sign-in for JobAgent</summary>
        <p>This uses the same installed Codex CLI, with a separate private login context so JobAgent cannot use your normal coding configuration. Run the command in your own terminal and finish sign-in yourself.</p>
        <Command label="sign-in command" value={data.login_command}/>
      </details>}
    </>}
  </Card>
}
