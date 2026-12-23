import { useRef, useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { ArrowUpRight, Download, Cpu, Copy } from "lucide-react"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Badge, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { ProfileError, profileRequest } from "@/lib/profile"
import "./ollama-setup.css"

const models = [
  { id: "qwen3:0.6b", name: "Qwen3 0.6B", size: "~523 MB", note: "Recommended for older laptops. Lower memory demand and faster CPU inference." },
  { id: "qwen3:1.7b", name: "Qwen3 1.7B", size: "~1.4 GB", note: "Optional larger model. More disk space, memory and processing time." },
] as const
type Model = typeof models[number]["id"]
type Pull = {model: Model; state: "downloading" | "complete" | "cancelled" | "failed"; phase: string; completed: number | null; total: number | null; known_completed?: number | null; known_total?: number | null; elapsed_seconds?: number; eta_seconds?: number | null}
type Status = { binary_found: boolean; reachable: boolean; installed: string[]; supported: Record<Model, boolean>; configured_model: string; provider: string; busy: boolean; pull: Pull | null }
type Action = { action: "pull"; model: Model } | { action: "select"; model: string } | { action: "cancel" }
const key = ["discovery", "ollama-setup"] as const
const installCommand = "curl -fsSL https://ollama.com/install.sh | sh"
const startCommand = "ollama serve"

function formatBytes(bytes: number) {
  return bytes >= 1e9 ? (bytes / 1e9).toFixed(2) + " GB" : (bytes / 1e6).toFixed(1) + " MB"
}
function formatDuration(seconds: number) {
  if (seconds < 60) return Math.floor(seconds) + "s"
  const minutes = Math.floor(seconds / 60)
  return minutes < 60 ? minutes + "m " + Math.floor(seconds % 60) + "s" : Math.floor(minutes / 60) + "h " + minutes % 60 + "m"
}

export function OllamaSetup() {
  const client = useQueryClient()
  const [notice, setNotice] = useState("")
  const [modelChoice, setModelChoice] = useState("")
  const refreshRequested = useRef(false)
  const query = useQuery({
    queryKey: key, retry: false, gcTime: 0,
    queryFn: async (): Promise<Status> => {
      const refresh = refreshRequested.current
      refreshRequested.current = false
      return (await profileRequest("/settings/ollama" + (refresh ? "?refresh=true" : ""))).json()
    },
    refetchInterval: ({ state }) => state.data?.pull?.state === "downloading" ? 1500 : false,
  })
  const change = useMutation({
    mutationFn: async (command: Action) => {
      const response = await profileRequest("/settings/ollama/" + command.action, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(command.action === "cancel" ? {} : { model: command.model }),
      })
      return response.json()
    },
    onSuccess: (_result, command) => {
      if (command.action === "select") {
        setNotice(command.model + " selected for CV generation.")
        void client.invalidateQueries({ queryKey: ["discovery", "agent"] })
        void client.invalidateQueries({ queryKey: ["discovery", "cv-provider"] })
      }
      return client.invalidateQueries({ queryKey: key })
    },
    onError: () => { void query.refetch() },
  })
  const data = query.data
  const pull = data?.pull
  const busy = !!data?.busy || pull?.state === "downloading" || change.isPending
  const selectedTag = data?.installed.includes(modelChoice) ? modelChoice
    : data?.installed.includes(data.configured_model) ? data.configured_model : data?.installed[0] ?? ""
  function selectInstalled(model: string) {
    if (busy || !data?.reachable || !data.installed.includes(model)) return
    if (!window.confirm("Use " + model + " for local CV generation? It will only run when you explicitly request an Ollama-assisted CV.")) return
    setNotice("")
    change.mutate({action: "select", model})
  }
  function act(action: "pull" | "select", model: typeof models[number]) {
    if (action === "select") { selectInstalled(model.id); return }
    if (busy || !data?.reachable) return
    if (!window.confirm("Download " + model.name + " (" + model.size + ") using your local Ollama server? This uses internet bandwidth and disk space; it will not activate the model.")) return
    setNotice("")
    change.mutate({ action: "pull", model: model.id })
  }

  async function copy(command: string) {
    try {
      await navigator.clipboard.writeText(command)
      setNotice("Command copied. Review and run it in your own terminal.")
    } catch {
      setNotice("Clipboard unavailable. Select and copy the command shown above manually.")
    }
  }

  return <Card className="panel ollama-setup">
    <SectionHeader title="Local models" description="Choose an installed Ollama text model or download a recommended small model." action={
      data ? <Badge tone={data.reachable ? "success" : "warning"} dot>{data.reachable ? "Ollama connected" : "Ollama unavailable"}</Badge> : undefined
    }/>
    {query.isPending ? <Skeleton label="Checking Ollama setup"/> : query.isError ? <p role="alert">
      {query.error instanceof ProfileError && query.error.status === 401 ? <Link to="/profile">Unlock My profile to manage local models.</Link> : query.error.message}
    </p> : data && <>
      {!data.reachable && <div className="ollama-help">
        <h3>{data.binary_found ? "Start your local Ollama server" : "Add Ollama to your computer"}</h3>
        <p>{data.binary_found ? "Ollama was found on this computer, but its local server isn't responding." : "The Ollama command was not found and the local server is not responding. Follow the official Linux setup instructions."}</p>
        {!data.binary_found && <>
          <p>1. Review the official installer. It downloads and runs Ollama's installer in your terminal and may request Linux administrator permission. JobAgent will not run it for you.</p>
          <div className="ollama-command"><code>{installCommand}</code><Button size="sm" onClick={() => void copy(installCommand)}><Copy size={14} aria-hidden="true"/>Copy install command</Button></div>
        </>}
        <p>{data.binary_found ? "Start Ollama if no service is running, then refresh status." : "2. After installation, start Ollama if no service is already running."}</p>
        <div className="ollama-command"><code>{startCommand}</code><Button size="sm" onClick={() => void copy(startCommand)}><Copy size={14} aria-hidden="true"/>Copy start command</Button></div>
        <p>Return here and refresh status; then download a model below.</p>
        <a href="https://docs.ollama.com/linux" target="_blank" rel="noopener noreferrer">Official Linux installation guide <ArrowUpRight size={14} aria-hidden="true"/></a>
      </div>}
      {data.reachable && <div className="ollama-help">
        <div className="toolbar"><h3>Installed model for CV generation</h3>
          <Badge tone={data.provider === "ollama" && data.installed.includes(data.configured_model) ? "success" : "neutral"}>{data.provider === "ollama" ? "Ollama provider" : "Not active"}</Badge></div>
        {data.installed.length ? <div className="ollama-model-select">
          <label>Installed local model
            <NativeSelect value={selectedTag} onChange={event => setModelChoice(event.target.value)} disabled={busy}>
              {data.installed.map(name => <NativeSelectOption key={name} value={name}>{name}</NativeSelectOption>)}
            </NativeSelect>
          </label>
          <Button onClick={() => selectInstalled(selectedTag)} disabled={busy || !selectedTag || data.provider === "ollama" && selectedTag === data.configured_model}>
            {data.provider === "ollama" && selectedTag === data.configured_model ? "Selected for CV generation" : "Use selected model"}
          </Button>
        </div> : <p>No local models installed. Download a recommended model below or install another Ollama text model.</p>}
        <p>Want another model? Run <code>ollama pull &lt;model&gt;</code> in your terminal, then select Refresh Ollama status. Only local text-generation models can be used; cloud models are excluded. Larger models may not fit your RAM.</p>
        <Button variant="outline" size="sm" disabled={query.isFetching || change.isPending} onClick={() => { setNotice(""); change.reset(); refreshRequested.current = true; void query.refetch() }}>Refresh Ollama status</Button>
      </div>}
      <h3 className="ollama-recommend-title">Recommended downloads</h3>
      <div className="ollama-model-grid">
        {models.map(model => {
          const installed = data.supported[model.id]
          const selected = data.provider === "ollama" && data.configured_model === model.id && installed
          return <div key={model.id} className="ollama-model">
            <div className="ollama-model-title"><span className="icon-tile"><Cpu size={17} aria-hidden="true"/></span><h3>{model.name}</h3><Badge tone={selected ? "success" : "neutral"}>{selected ? "Active" : installed ? "Installed" : data.reachable ? "Not installed" : "Unknown"}</Badge></div>
            <p className="ollama-size">{model.id} · {model.size}</p>
            <p>{model.note}</p>
            <Button variant={installed ? "outline" : "default"} disabled={busy || !data.reachable || selected} onClick={() => act(installed ? "select" : "pull", model)}>
              {!installed && <Download size={15} aria-hidden="true"/>}
              {selected ? "Selected for CV generation" : installed ? "Use for CV generation" : "Download model"}
            </Button>
          </div>
        })}
      </div>
      {pull && <div className="ollama-pull" aria-live="polite">
        <div className="toolbar"><strong>{pull.model}</strong><Badge tone={pull.state === "failed" ? "danger" : pull.state === "complete" ? "success" : "neutral"}>{pull.state}</Badge></div>
        <p>{pull.phase}</p>
        {pull.state === "downloading" && <>
          {pull.known_total && pull.known_completed != null
            ? <><progress aria-label="Known model layers download" max={pull.known_total} value={pull.known_completed}/>
              <p>{Math.floor(100 * pull.known_completed / pull.known_total)}% of known layers · {formatBytes(pull.known_completed)} / {formatBytes(pull.known_total)} · {formatBytes(Math.max(0, pull.known_total - pull.known_completed))} left</p>
              <p>Elapsed {formatDuration(pull.elapsed_seconds ?? 0)} · {pull.eta_seconds == null ? "Estimating time left…" : "Estimated time left " + formatDuration(pull.eta_seconds)}. More layers may be reported.</p></>
            : pull.total && pull.completed !== null
              ? <><progress aria-label="Current model layer download" max={pull.total} value={pull.completed}/><p>{Math.floor(100 * pull.completed / pull.total)}% of current layer · {formatBytes(Math.max(0, pull.total - pull.completed))} left</p><p>Elapsed {formatDuration(pull.elapsed_seconds ?? 0)} · Estimating time left…</p></>
              : <><progress aria-label="Model download progress"/><p>Elapsed {formatDuration(pull.elapsed_seconds ?? 0)} · Waiting for size and timing information…</p></>}
          <Button variant="outline" size="sm" disabled={change.isPending} onClick={() => change.mutate({ action: "cancel" })}>Cancel download request</Button>
        </>}
      </div>}
      {data.reachable && <p className="ollama-installed">Installed local models: {data.installed.length ? data.installed.join(", ") : "None"}. Configured model: {data.configured_model}. Active CV provider: {data.provider}.</p>}
      {busy && !pull && <p>CV selection in progress. Wait before downloading or changing models.</p>}
      <p className="ollama-note">Downloads are optional and start only when you confirm. Model files use disk space and inference uses local CPU/RAM; downloaded models are never activated automatically. No ChatGPT allowance is used.</p>
    </>}
    {change.error && <p role="alert">{change.error.message}</p>}
    {notice && <p role="status">{notice}</p>}
    {!data?.reachable && <Button variant="outline" size="sm" disabled={query.isFetching || change.isPending} onClick={() => { setNotice(""); change.reset(); refreshRequested.current = true; void query.refetch() }}>Refresh Ollama status</Button>}
  </Card>
}
