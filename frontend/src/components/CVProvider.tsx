import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Badge, SectionHeader } from "@/components/ui/workspace"
import { Card } from "@/components/ui/card"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { discover } from "@/lib/discovery"
import { ProfileError } from "@/lib/profile"

function Failure({ error }: { error: Error }) {
  return (
    <p role="alert">
      {error instanceof ProfileError && error.status === 401 ? (
        <Link to="/profile">Unlock My profile to use discovery →</Link>
      ) : (
        error.message
      )}
    </p>
  )
}
export function Agent({ settings = false }: { settings?: boolean } = {}) {
  const client = useQueryClient()
  const change = useMutation({
    mutationFn: ({path, body}: {path:string; body:unknown}) => discover(path,body),
    onSuccess: () => client.invalidateQueries({queryKey:["discovery"]}),
  })
  const query = useQuery({
    queryKey: ["discovery", "agent"],
    queryFn: () =>
      discover<{
        provider: "codex" | "ollama" | "template"
        model: string
        effort?: string
        daily_cap?: number
        connection: string
        busy: boolean
        job: number | null
        error: string | null
      }>("/agent"),
    refetchInterval: q => q.state.error instanceof ProfileError && q.state.error.status === 401 ? false :
      !settings && (q.state.data?.busy || q.state.data?.job) ? 5000 : 15000,
    retry: false,
  })
  const a = query.data
  return (
    <Card className="panel profile">
      <SectionHeader title="CV generation" description="Only your explicit requests use a model" action={a && <Badge dot tone={a.connection !== "Unavailable" ? "success" : "warning"}>{a.connection}</Badge>} />
      {query.error ? <Failure error={query.error} /> : a ? (
        <>
          {settings && <label>CV provider
            <NativeSelect value={a.provider} disabled={change.isPending || a.busy}
              onChange={e => change.mutate({path: "/agent/provider", body: {provider: e.target.value}})}>
              <NativeSelectOption value="codex">Codex CLI · ChatGPT cloud (recommended)</NativeSelectOption>
              <NativeSelectOption value="ollama">Ollama · local model</NativeSelectOption>
              <NativeSelectOption value="template">Template only · no model</NativeSelectOption>
            </NativeSelect>
          </label>}
          {change.error && <Failure error={change.error} />}
          <p>Selected model · <strong>{a.model}</strong>{a.provider === "ollama" && <> · <Link to="/settings#settings-ollama">Choose installed model</Link></>}</p>
          {a.effort && <p>Reasoning · {a.effort} · Standard speed · {a.daily_cap} attempts per UTC day</p>}
          <p>Activity · {a.job ? "Analyzing opportunity " + a.job : a.busy ? "Processing" : "Idle"}</p>
          {a.error && <p role="alert">{a.error}</p>}
          <p>{a.provider === "codex" ? "Remote selection uses ChatGPT allowance. Status checks the CLI login only."
            : a.provider === "ollama" ? "Uses an installed local model. Select any compatible model in Settings → Local models."
            : "Uses local rules and templates without inference."} No automatic provider switching.</p>
        </>
      ) : (
        <p>Checking CV provider…</p>
      )}
    </Card>
  )
}
