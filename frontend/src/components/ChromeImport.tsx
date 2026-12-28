import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Textarea } from "@/components/ui/textarea"
import { downloadProfileFile } from "@/lib/profile"
import { discover } from "@/lib/discovery"

type Preview = {
  index: number
  source: string
  status: "new" | "saved" | "duplicate"
  url: string
  title: string
  company: string
  location: string
  description: string
  published: string | null
}

export function ChromeImport({ sources }: { sources: Record<string,string> }) {
  const client = useQueryClient()
  const [raw, setRaw] = useState("")
  const [rows, setRows] = useState<Preview[]>([])
  const [selected, select] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  const [error, setError] = useState("")
  const fresh = rows.filter(row => row.status === "new")
  function reset(value: string) {
    setRaw(value)
    setRows([])
    select([])
    setNotice("")
    setError("")
  }

  async function submit(save: boolean) {
    if (busy) return
    setBusy(true)
    setError("")
    setNotice("")
    try {
      const batch: unknown = JSON.parse(raw)
      if (!batch || typeof batch !== "object" || !("format" in batch) || batch.format !== "jobagent-collector-v1")
        throw new Error("Paste a batch copied from JobAgent Collector.")
      if (!save) {
        const preview = await discover<Preview[]>("/collector/preview", batch)
        setRows(preview)
        select(preview.filter(row => row.status === "new").map(row => row.index))
        return
      }
      const result = await discover<{ added:number; skipped:number }>("/collector/import", { batch, selected })
      reset("")
      setNotice(`Saved ${result.added} jobs. Skipped ${result.skipped} already saved during review. Check your results filters if jobs are hidden.`)
      await client.invalidateQueries({ queryKey: ["discovery"] })
    } catch (err) {
      setError(err instanceof SyntaxError ? "Paste the complete batch from JobAgent Collector." :
        err instanceof Error ? err.message : "Could not process this batch.")
    } finally {
      setBusy(false)
    }
  }

  return <Card className="panel">
    <h2>Chrome import</h2>
    <p>In JobAgent Collector, choose <strong>Copy selected</strong>. Paste the batch below to review it. Only selected new links will be saved as excerpts.</p>
    <Button variant="outline" onClick={() => {
      void downloadProfileFile("/discovery/collector/extension.zip","JobAgent-Collector.zip")
        .catch(() => setError("Could not download the extension. Use the chrome-extension folder in your checkout."))
    }}>Download Chrome extension</Button>
    <details><summary>Install the extension</summary>
      <p>Extract the ZIP. Open <code>chrome://extensions</code>, enable Developer mode, choose Load unpacked and select the extracted folder containing <code>manifest.json</code>. Open JobAgent Collector, choose boards and click Search Google. Copy the Google results page and paste it into Collector. No local search service is required.</p>
    </details>
    {!rows.length ? <>
      <Textarea aria-label="Collector batch" className="my-3 max-h-40" rows={4} value={raw} disabled={busy}
        placeholder="Paste with Ctrl+V or ⌘V" onChange={event => reset(event.target.value)} />
      <Button disabled={busy || !raw.trim()} onClick={() => void submit(false)}>{busy ? "Checking…" : "Preview jobs"}</Button>
    </> : <>
      <p role="status">{fresh.length} new · {rows.length - fresh.length} already saved or repeated</p>
      <div className="max-h-96 overflow-auto divide-y">
        {rows.map(row => <div className="py-3 wrap-anywhere" key={row.index}>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={selected.includes(row.index)} disabled={busy || row.status !== "new"}
              onChange={e => select(e.target.checked ? [...selected,row.index] : selected.filter(i=>i!==row.index))}/>
            <strong>{row.title}</strong>
          </label>
          <small>{[sources[row.source],row.company,row.location,row.published,row.status].filter(Boolean).join(" · ")} · <a className="underline" href={row.url} rel="noreferrer" target="_blank">Open listing ↗</a></small>
          {row.description && <details><summary>Excerpt</summary><p>{row.description}</p></details>}
        </div>)}
      </div>
      <div className="toolbar mt-3">
        <Button disabled={busy || !selected.length} onClick={() => void submit(true)}>{busy ? "Saving…" : `Import selected (${selected.length})`}</Button>
        <Button variant="outline" disabled={busy} onClick={() => reset("")}>Discard batch</Button>
      </div>
    </>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </Card>
}
