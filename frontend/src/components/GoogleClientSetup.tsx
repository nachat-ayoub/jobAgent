import { useRef, useState } from "react"
import { ArrowUpRight, Copy, FileJson, RefreshCw, Upload } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { profileRequest } from "@/lib/profile"
import "./google-client-setup.css"

export type GoogleClientInfo = {
  configured: boolean
  client_present?: boolean
  client_path?: string
  client_install_command?: string
  pending: boolean
  account: string | null
}
type Service = "gmail" | "calendar"
const info = {
  gmail: { label: "Gmail", library: "gmail.googleapis.com", guide: "https://developers.google.com/workspace/gmail/api/quickstart/python", scope: "Gmail read-only", scopes:["gmail.readonly"] },
  calendar: { label: "Calendar", library: "calendar-json.googleapis.com", guide: "https://developers.google.com/workspace/calendar/api/quickstart/python", scope: "read the calendar list and manage confirmed events on owned calendars", scopes:["calendar.calendarlist.readonly","calendar.events.owned"] },
}

function External({href,children}: {href:string; children:React.ReactNode}) {
  return <a href={href} target="_blank" rel="noreferrer">{children} <ArrowUpRight size={12} aria-hidden="true"/></a>
}

export function GoogleClientSetup({service,status,refresh}: {service:Service;status:GoogleClientInfo;refresh:()=>Promise<unknown>}) {
  const details = info[service]
  const fileInput = useRef<HTMLInputElement>(null)
  const [file,setFile] = useState<File|null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [notice,setNotice] = useState("")
  const [refreshing,setRefreshing] = useState(false)
  const canUpload = !status.client_present && !status.account && !status.pending
  if (status.configured) return null

  async function upload() {
    if (!file || !canUpload || busy) return
    if (file.size === 0 || file.size > 65536) {setError("Choose a non-empty JSON file up to 64 KiB."); return}
    setBusy(true); setError(""); setNotice("")
    try {
      await profileRequest("/" + service + "/client", {
        method:"POST", headers:{"Content-Type":"application/json"}, body:file,
      })
      setFile(null)
      if (fileInput.current) fileInput.current.value = ""
      setNotice("Desktop client saved locally. Connect to authorize separately.")
      await refresh()
    } catch (err) {setError(err instanceof Error ? err.message : "Could not save this file.")}
    finally {setBusy(false)}
  }
  async function check() {
    setRefreshing(true); setError("")
    try {await refresh()}
    finally {setRefreshing(false)}
  }

  return <section className="google-client-setup" aria-label={details.label + " setup"}>
    <div className="google-client-intro"><FileJson size={23} aria-hidden="true"/><div>
      <h3>{status.client_present ? "Local client needs attention" : "Set up Google access"}</h3>
      <p>JobAgent needs a <strong>Desktop OAuth client JSON</strong> from your own Google Cloud project. It is not an API key. Saving the JSON here does not connect your account or send the file to Google.</p>
    </div></div>
    <ol className="google-client-steps">
      <li><strong>Create or select a Google Cloud project.</strong> <External href="https://console.cloud.google.com/projectcreate">Open Cloud Console</External></li>
      <li><strong>Enable the {details.label} API.</strong> <External href={"https://console.cloud.google.com/apis/library/" + details.library}>Open API library</External></li>
      <li><strong>Configure consent.</strong> In Google Auth Platform set up Branding, Audience and Data Access. For a personal external app in testing, add your Google account under Audience → Test users. Use only the permissions requested by JobAgent: {details.scope}. In Data Access → Add or remove scopes, add {details.scopes.length===1?"this scope":"these scopes"}:<ul className="google-client-scopes">{details.scopes.map(scope=><li key={scope}><code>{"https://www.googleapis.com/auth/"+scope}</code></li>)}</ul><External href="https://console.cloud.google.com/auth/overview">Open Auth Platform</External></li>
      <li><strong>Create a Desktop app OAuth client.</strong> In Clients choose Create client, set Application type to Desktop app, then download its JSON file. <External href="https://console.cloud.google.com/auth/clients">Open OAuth clients</External> · <External href={details.guide}>Official guide</External></li>
      <li><strong>Save the downloaded file below.</strong> The client is kept on this computer. Then click Connect and complete the separate Google consent screen.</li>
    </ol>
    {status.client_present ? <p role="alert">A local client file already exists, but it could not be read. Check its permissions (0600), owner, and JSON format. JobAgent will not replace it automatically.</p>
      : status.account || status.pending ? <p>Disconnect the existing authorization locally before installing a missing client. Your saved recruitment records are retained.</p>
      : <div className="google-client-upload">
        <label>Downloaded {details.label} OAuth client JSON
          <Input ref={fileInput} type="file" accept=".json,application/json" disabled={busy}
            onChange={evt=>{setFile(evt.currentTarget.files?.[0]??null);setError("");setNotice("")}}/>
        </label>
        <Button type="button" disabled={!file || busy} onClick={()=>void upload()}><Upload size={15} aria-hidden="true"/>{busy ? "Saving locally…" : "Save client JSON"}</Button>
      </div>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <div className="profile-actions">
      <Button type="button" variant="outline" size="sm" disabled={refreshing || busy} onClick={()=>void check()}><RefreshCw size={14} aria-hidden="true"/> {refreshing ? "Checking…" : "Refresh configuration"}</Button>
    </div>
    <details className="google-client-manual">
      <summary>Prefer the terminal? Local file instructions</summary>
      <p>Private destination: <code>{status.client_path || service+"/client.json"}</code>. Keep this file outside Git with owner-only permissions.</p>
      {status.client_install_command && canUpload && <>
        <p>Copy this into your terminal, then type the full path of the downloaded Desktop OAuth JSON when prompted. It refuses to overwrite a client or existing authorization.</p>
        <pre>{status.client_install_command}</pre>
        <Button type="button" variant="outline" size="sm" onClick={async()=>{
          try {await navigator.clipboard.writeText(status.client_install_command!);setNotice("Terminal command copied.")}
          catch {setNotice("Copy the command shown above manually.")}
        }}><Copy size={14} aria-hidden="true"/>Copy install command</Button>
      </>}
      <p>After installing the file or correcting permissions, refresh configuration. Do not paste client secrets or tokens into the dashboard, chat or Git.</p>
    </details>
  </section>
}
