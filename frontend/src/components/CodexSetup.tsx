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
  install_blocker?: "supported" | "custom_override" | "managed_exists" | "node" | "npm" | "busy" | null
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

const nodeCheck = "node --version\nnpm --version\ncommand -v node\ncommand -v npm"
const nodeUpgrade = "nvm install 24\nnvm use 24\nnode --version\nnpm --version"
const servicePath = String.raw`bash -c 'set -e
node -e "if (Number(process.versions.node.split(\".\")[0]) < 24) process.exit(1)" || { echo "Node.js 24+ is required in this terminal." >&2; exit 1; }
npm --version >/dev/null
node_path=$(command -v node)
npm_path=$(command -v npm)
[[ "$node_path" = /* && "$npm_path" = /* ]] || { echo "Use absolute executable paths." >&2; exit 1; }
printf "export PATH=%q:%q:\$PATH\n" "$(dirname "$node_path")" "$(dirname "$npm_path")"'`
const editEnvironment = "nano .env"
const restartService = "./jobagent restart"

function Command({ label, value }: { label: string; value: string }) {
  const field = useRef<HTMLTextAreaElement>(null)
  const [message, setMessage] = useState("")
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setMessage("Copied. Run it yourself in your terminal.")
    } catch {
      field.current?.focus()
      field.current?.select()
      setMessage("Clipboard unavailable. Command selected; copy manually.")
    }
  }
  return <div className="codex-command">
    <textarea ref={field} readOnly rows={Math.min(8, value.split("\n").length)} aria-label={label} value={value}/>
    <Button size="sm" type="button" onClick={() => void copy()}><Copy size={15} aria-hidden="true"/> Copy {label}</Button>
    {message && <p role="status">{message}</p>}
  </div>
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
  const needsInstall = data && ["missing", "unsupported", "unreadable"].includes(data.connection)
  const isUpdate = !!data?.installed_version
  const installLabel = isUpdate ? `Update JobAgent CLI to ${data?.supported_version}` : "Install Codex CLI"
  const blocker = data?.install_blocker ?? (data?.custom_override ? "custom_override" : data?.managed_exists ? "managed_exists" :
    data?.requires_node ? "node" : !data?.npm_version ? "npm" : data?.connection === "busy" ? "busy" : null)
  const blockerText = blocker === "node" ? `JobAgent sees Node ${data?.node_version ?? "not detected"}; Node.js 24+ is required to install.`
    : blocker === "npm" ? "npm must be available on JobAgent's service PATH."
    : blocker === "custom_override" ? "The CLI path is explicitly configured; JobAgent will not replace it."
    : blocker === "managed_exists" ? "The dedicated release directory exists and will not be overwritten."
    : blocker === "busy" ? "Wait for the current operation to finish." : "Refresh status to check whether installation is available."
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
      {needsInstall && <div className="codex-install-action">
        <div><strong>{isUpdate ? "Install the supported update" : "Install the supported CLI"}</strong>
          <p>JobAgent uses a separate, pinned installation of {data.supported_version}. Your existing CLI is preserved.</p></div>
        <Button type="button" variant="default" disabled={!canInstall} aria-describedby={!canInstall ? "codex-install-blocker" : undefined}
          onClick={() => setConfirming(true)}><Download size={16} aria-hidden="true"/>{installLabel}</Button>
        {!canInstall && <p id="codex-install-blocker" role="status">{blockerText}</p>}
      </div>}
      <div className="toolbar">
        <Button type="button" disabled={query.isFetching || !!installing} onClick={refresh}><RefreshCw size={16} aria-hidden="true"/> Refresh status</Button>
        <Button type="button" disabled={updates.isPending || !!installing} onClick={() => updates.mutate()}>
          {updates.isPending ? "Checking registry…" : "Check for updates"}
        </Button>
      </div>
      {updates.data && <p role="status">Latest stable registry release: {updates.data.latest_version}.
        {updates.data.newer_release
          ? ` Newer than JobAgent’s validated ${data.supported_version}. Updating to it is blocked until the security switches are verified. The supported update above remains the only installable release.`
          : " No newer stable release than JobAgent’s supported version."}</p>}
      {updates.error && <Failure error={updates.error}/>}
      {needsInstall && (data.requires_node || !data.npm_version) && <details className="codex-terminal" open>
        <summary><Terminal size={16} aria-hidden="true"/> Fix Node/npm for JobAgent</summary>
        <p>Install Node.js 24 or later with npm, or use the supported Node version already installed in your terminal. The background service can see a different PATH from your shell.</p>
        <h4>1. Check your terminal</h4>
        <Command label="terminal version check" value={nodeCheck}/>
        <p>If this terminal already has Node 24+ and npm, go directly to step 3.</p>
        <h4>2. If needed, use Node 24 in your existing version manager</h4>
        <p>If you already use nvm, run these commands (no sudo needed). Otherwise use the <a href="https://nodejs.org/en/download" target="_blank" rel="noopener noreferrer">official Node.js Linux installation instructions</a> or your existing manager. Do not replace your system Node or global Codex installation just for JobAgent.</p>
        <Command label="Node 24 commands" value={nodeUpgrade}/>
        <h4>3. Make that runtime visible to JobAgent</h4>
        <p>In the terminal where Node 24+ works, run this command to print the exact PATH line. It reads the terminal's executable paths; it does not edit any files.</p>
        <Command label="service PATH command" value={servicePath}/>
        <p>From your JobAgent repository, open the private <code>.env</code> file and add the printed <code>export PATH=…</code> line at the end (replace an old PATH override if needed). Save it. Do not paste any secrets into this dashboard.</p>
        <Command label="open environment file" value={editEnvironment}/>
        <p>Finish any running search or generation, then restart the user service from the repository. Return here, click <b>Refresh status</b>, and use the supported update button.</p>
        <Command label="restart JobAgent" value={restartService}/>
      </details>}
      {data.custom_override && needsInstall && <details className="codex-terminal" open>
        <summary><Terminal size={16} aria-hidden="true"/> Remove the override for the dedicated installation</summary>
        <p>A custom <code>JOBAGENT_CODEX_BIN</code> is configured. JobAgent preserves it. In the project’s private <code>.env</code>, comment out that setting (or set it to the documented dedicated path), without removing unrelated settings. Restart the service when idle, refresh, then install the supported release.</p>
        <Command label="edit custom binary setting" value={editEnvironment}/>
        <Command label="restart after override change" value={restartService}/>
      </details>}
      {data.managed_exists && needsInstall && !data.custom_override && <details className="codex-terminal" open>
        <summary><Terminal size={16} aria-hidden="true"/> Repair the dedicated installation</summary>
        <p>The dedicated version directory already exists and was not detected as usable. If you have verified it is broken, finish active work and move that directory aside rather than deleting it. The following command preserves the old directory as a backup; refresh status afterward to enable installation.</p>
        <Command label="preserve old dedicated directory" value={`mv -T --no-clobber -- "$HOME/.local/jobagent-cli/managed-${data.supported_version}" "$HOME/.local/jobagent-cli/managed-${data.supported_version}.backup-$(date +%Y%m%d-%H%M%S)"`}/>
      </details>}
      {installing && <div className="codex-setup-progress" role="status">
        <strong>{data.stage ?? "Starting installation"}</strong>
        <progress aria-label="Codex CLI installation progress"/>
        <small>Elapsed {Math.floor((data.elapsed_seconds ?? 0) / 60)}m {(data.elapsed_seconds ?? 0) % 60}s · npm does not expose reliable remaining time. Download and verification may take a few minutes.</small>
      </div>}
      {!installing && data.install_error && <p role="alert">{data.install_error}</p>}
      {!installing && data.stage === "Installation complete" && <p role="status">Supported Codex CLI installed. Check the sign-in status below.</p>}
      {data.connection === "busy" && !installing && <p>Wait for the current CV or setup operation, then refresh status.</p>}
      {install.error && <Failure error={install.error}/>}
      {confirming && canInstall && <div className="codex-setup-confirm" role="group" aria-label="Confirm Codex CLI installation">
        <strong>{isUpdate ? "Update JobAgent CLI to" : "Install Codex CLI"} {data.supported_version}?</strong>
        <p>Downloads the official pinned npm package into JobAgent’s owner-only user-space directory. It does not change your normal CLI, run an AI model, use Codex allowance, or sign in for you.</p>
        <div className="toolbar">
          <Button type="button" onClick={() => setConfirming(false)}>Cancel</Button>
          <Button type="button" variant="default" onClick={() => { setConfirming(false); install.mutate(data.supported_version) }}>Confirm {isUpdate ? "update" : "install"} {data.supported_version}</Button>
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
