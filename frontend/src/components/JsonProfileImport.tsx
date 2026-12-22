import { useRef, useState } from "react"
import { Copy, Download, FileJson, Upload } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Badge } from "@/components/ui/workspace"
import { downloadProfileFile, profileRequest, type ProfileItem, type Section } from "@/lib/profile"
import { buildProfilePrompt } from "@/lib/profile-json"

type Props = {
  busy: boolean
  revision: number
  sections: Section[]
  perform: (work: () => Promise<void | string>, message: string) => Promise<void>
}
type Preview = {
  revision: number
  proposals: ProfileItem[]
  duplicates: number
  matched_pending: number[]
}

export function JsonProfileImport({busy, revision, sections, perform}: Props) {
  const [preview, setPreview] = useState<Preview>()
  const [copyStatus, setCopyStatus] = useState("")
  const promptRef = useRef<HTMLTextAreaElement>(null)
  const promptDetails = useRef<HTMLDetailsElement>(null)
  const prompt = buildProfilePrompt(sections)
  const ready = preview?.proposals.filter(item => item.status === "ready") ?? []
  const attention = (preview?.proposals.length ?? 0) - ready.length
  const stale = !!preview && revision !== preview.revision
  const sectionByKey = new Map(sections.map(section => [section.key, section]))

  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt)
      setCopyStatus("Prompt copied. Paste it into ChatGPT with your master CV.")
    } catch {
      if (promptDetails.current) promptDetails.current.open = true
      promptRef.current?.focus()
      promptRef.current?.select()
      setCopyStatus("Clipboard unavailable. The prompt is selected; copy it manually.")
    }
  }

  function upload(file: File) {
    setPreview(undefined)
    void perform(async () => {
      if (file.size > 2 * 1024 * 1024) throw new Error("Maximum JSON size is 2 MiB")
      const response = await profileRequest("/imports/json", {
        method: "POST", headers: {"Content-Type": "application/json", "X-Profile-Name": encodeURIComponent(file.name)},
        body: file,
      })
      const result: Preview = await response.json()
      setPreview(result)
      return "JSON profile checked. Confirm the ready facts below."
    }, "")
  }

  function approve() {
    if (!preview || stale || !ready.length) return
    void perform(async () => {
      await profileRequest("/proposals/approve", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({revision: preview.revision, ids: ready.map(item => item.id)}),
      })
      setPreview(undefined)
      return `${ready.length} facts verified. ${attention ? `${attention} still need review in the queue.` : "Profile import complete."}`
    }, "")
  }

  return <Card className="panel json-profile-import">
    <header className="section-header">
      <div><div className="toolbar"><FileJson size={20}/><Badge tone="info">Recommended</Badge></div>
        <h2>Import a JSON profile</h2>
        <p>Prepare your whole profile once with ChatGPT, then import it locally. No AI calls are made by JobAgent.</p>
      </div>
    </header>
    <ol className="import-steps">
      <li>
        <h3><span className="step-index">1</span> Copy the prompt</h3>
        <p>Paste it into ChatGPT with the CV information you choose to share, answer any follow-up questions, and download the JSON it prepares.</p>
        <details className="prompt-details" ref={promptDetails}><summary>View the prompt</summary><label>ChatGPT profile prompt<Textarea ref={promptRef} rows={10} className="field-sizing-fixed max-h-56 resize-y overflow-auto" readOnly value={prompt}/></label></details>
        <div className="profile-actions">
          <Button variant="default" type="button" onClick={() => void copyPrompt()} disabled={!sections.length}><Copy size={16}/> Copy ChatGPT prompt</Button>
          <Button type="button" disabled={busy} onClick={() => void perform(
            () => downloadProfileFile("/json/schema", "profile.schema.json"), "JSON schema downloaded"
          )}><Download size={16}/> Download JSON schema</Button>
        </div>
        {copyStatus && <p role="status">{copyStatus}</p>}
      </li>
      <li>
        <h3><span className="step-index">2</span> Upload your PROFILE.json</h3>
        <p>UTF-8 JSON, up to 2 MiB. Your file may contain private contact details; store it outside GitHub. Never include account secrets.</p>
        <label><span className="toolbar"><Upload size={16}/> Choose JSON profile file</span>
          <Input type="file" accept=".json,application/json" disabled={busy} onChange={event => {
            const file = event.target.files?.[0]
            event.target.value = ""
            if (file) upload(file)
          }}/></label>
      </li>
      <li>
        <h3><span className="step-index">3</span> Confirm your imported facts</h3>
        <p>Approve the ready facts from this file together. Exact pending matches are included explicitly. Existing verified facts are never overwritten; conflicts and incomplete entries remain in the review queue.</p>
        {preview && <section aria-label="JSON import preview" className="profile-record">
          <div className="toolbar">
            <Badge tone="success">{ready.length} ready</Badge>
            <Badge tone={attention ? "warning" : "neutral"}>{attention} need review</Badge>
            <Badge>{preview.duplicates} duplicates skipped</Badge>
            <Badge>{preview.matched_pending.length} existing pending matches</Badge>
          </div>
          {preview.proposals.length ? <div className="max-h-96 overflow-auto mt-3" tabIndex={0} aria-label="Imported facts">
            {preview.proposals.map(item => {
              const section = sectionByKey.get(item.section)
              return <article key={item.id}>
                <div className="toolbar">
                  <Badge tone={item.status === "ready" ? "success" : "warning"}>{item.status === "ready" ? "Ready to save" : (item.status ?? "Needs review").replaceAll("_", " ")}</Badge>
                  {preview.matched_pending.includes(item.id) && <Badge>Existing pending match</Badge>}
                </div>
                <small>{section?.label ?? item.section}</small>
                <p className="font-semibold whitespace-pre-wrap">{item.value}</p>
                {Object.entries(item.fields).map(([key, value]) => <p className="whitespace-pre-wrap" key={key}><strong>{section?.fields[key] ?? key}: </strong>{value}</p>)}
              </article>
            })}
          </div> : <p>No new or matching pending facts. Everything in this file is already verified.</p>}
          {(stale || ready.length > 0) && <div className="mt-3 grid justify-items-start gap-3">
            {stale && <p role="alert" className="m-0 w-full">The profile changed since this preview. Upload the file again to refresh the review.</p>}
            {ready.length > 0 && <Button className="primary" type="button" disabled={busy || stale} onClick={approve}>Confirm and save {ready.length} ready {ready.length === 1 ? "fact" : "facts"}</Button>}
          </div>}
        </section>}
      </li>
    </ol>
  </Card>
}
