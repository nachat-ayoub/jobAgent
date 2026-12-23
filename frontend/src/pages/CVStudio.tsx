import { DateTime } from "@/components/DateTime"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useEffect, useRef, useState } from "react"
import { Copy } from "lucide-react"
import { Link, useSearchParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { discover, type Listing } from "@/lib/discovery"
import { downloadProfileFile, profileRequest, ProfileError, type ProfileItem } from "@/lib/profile"

type Options = { job_id: number | null; language: string; template: string; kind: string; attachments?: ("cv" | "letter")[] }
type Draft = {
  revision: string; entries: ProfileItem[]; selected: number[]; draft: string | null
  reasons?: Record<number, string>; localization_review?: number[]; language_review?: number[]; draft_warnings?: string[]
}
type Document = {
  id: number
  version: number
  kind: string
  language: string
  template: string
  job_id: number | null
  created: string
  quality_issues?: string[]
  quality_suggestions?: string[]
}

function send(path: string, body: unknown) {
  return profileRequest("/documents" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
}

function ErrorMessage({ error }: { error: Error }) {
  return (
    <p role="alert">
      {error instanceof ProfileError && error.status === 401 ? (
        <Link to="/profile">Unlock My profile</Link>
      ) : (
        error.message
      )}
    </p>
  )
}

function CopyCVReview({doc}: {doc: Document}) {
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState("")
  const [error, fail] = useState<Error>()
  const [manual, setManual] = useState("")
  const promptRef = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (manual) {
      promptRef.current?.focus()
      promptRef.current?.select()
    }
  }, [manual])

  async function copy() {
    setBusy(true)
    setStatus("")
    fail(undefined)
    setManual("")
    try {
      const response = await profileRequest("/documents/" + doc.id + "/review-prompt")
      const {prompt} = await response.json() as {prompt: string}
      if (!prompt?.trim()) throw new Error("Review prompt unavailable.")
      try {
        await navigator.clipboard.writeText(prompt)
        setStatus("Copied. Review the text before pasting it into ChatGPT.")
      } catch {
        setManual(prompt)
        setStatus("Clipboard unavailable. The prompt is selected; copy it manually.")
      }
    } catch (e) {
      fail(e instanceof Error ? e : new Error("Could not prepare the review prompt."))
    } finally {
      setBusy(false)
    }
  }

  return <section className="cv-review-prompt space-y-2">
    <p>Evaluate this saved CV against its job in ChatGPT. Copies the extracted CV body, saved posting and relevant verified professional facts. The contact header is omitted and common contact details and credentials are redacted. Review the copied text before sharing. Nothing is sent automatically.</p>
    <Button type="button" disabled={busy} onClick={() => void copy()}><Copy size={16} aria-hidden="true"/>{busy ? "Preparing review prompt…" : "Copy CV review prompt"}</Button>
    {status && <p role="status">{status}</p>}
    {error && <ErrorMessage error={error}/>}
    {manual && <label>CV review prompt<Textarea ref={promptRef} readOnly rows={8} value={manual}/></label>}
  </section>
}

function Preview({ doc, pdf = doc.kind === "cv" }: { doc: Document; pdf?: boolean }) {
  const [preview, show] = useState("")
  const [error, fail] = useState<Error>()
  useEffect(() => {
    let active = true
    let url = ""
    profileRequest("/documents/" + doc.id + "/file" + (pdf && doc.kind === "letter" ? "?format=pdf" : ""))
      .then(async (response) => {
        if (!pdf) {
          const value = await response.text()
          if (active) show(value)
        } else {
          const value = await response.blob()
          if (active) {
            url = URL.createObjectURL(value)
            show(url)
          }
        }
      })
      .catch((e: Error) => {
        if (active) fail(e)
      })
    return () => {
      active = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [doc.id, doc.kind, pdf])
  return (
    <div>
      {doc.quality_issues?.length ? (
        <div role="status"><strong>Needs review</strong>
          <ul>{doc.quality_issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>
        </div>
      ) : null}
      {doc.quality_suggestions?.length ? (
        <div><strong>Writing suggestions</strong>
          <ul>{doc.quality_suggestions.map((issue) => <li key={issue}>{issue}</li>)}</ul>
        </div>
      ) : null}
      <h3>
        {doc.kind.toUpperCase()} · {doc.language.toUpperCase()} · Version {doc.version}
      </h3>
      {doc.kind === "cv" && doc.job_id !== null && <CopyCVReview key={doc.id} doc={doc}/>}
      {error ? (
        <ErrorMessage error={error} />
      ) : !preview ? (
        <p>Loading preview…</p>
      ) : pdf ? (
        <iframe
          title={"PDF preview " + doc.id}
          src={preview}
          style={{ width: "100%", height: "68vh", border: 0 }}
        />
      ) : (
        <pre style={{ whiteSpace: "pre-wrap" }}>{preview}</pre>
      )}
    </div>
  )
}

function WritingPreferences() {
  const cache = useQueryClient()
  const [style, setStyle] = useState<"standard" | "concise">()
  const key = ["documents", "writing-preference"]
  const settings = useQuery({
    queryKey: key,
    queryFn: async (): Promise<{ revision: number; style: "standard" | "concise" }> =>
      (await profileRequest("/documents/writing-preference")).json(),
    retry: false,
  })
  const save = useMutation({
    mutationFn: () => send("/writing-preference", { revision: settings.data?.revision, style }),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: key })
      setStyle(undefined)
    },
  })
  if (!settings.data || !settings.data.style) return null
  return <Card className="panel">
    <h2>Writing preferences</h2>
    <label>Motivation letter detail
      <NativeSelect value={style ?? settings.data.style} onChange={(event) => setStyle(event.target.value === "concise" ? "concise" : "standard")}>
        <NativeSelectOption value="standard">Standard · up to two evidence examples</NativeSelectOption>
        <NativeSelectOption value="concise">Concise · one evidence example</NativeSelectOption>
      </NativeSelect>
    </label>
    <Button disabled={!style || save.isPending} onClick={() => save.mutate()}>Save writing preference</Button>
    <p>Use Standard to reset the preference. Edit reviewed English and French wording for individual facts in <Link to="/profile">My profile</Link>.</p>
    {save.error && <ErrorMessage error={save.error} />}
  </Card>
}

export function CVStudio() {
  const [params] = useSearchParams()
  const initialJob = Number(params.get("job")) || null
  const [options, configure] = useState<Options>({
    job_id: initialJob,
    language: params.get("language") === "fr" ? "fr" : "en",
    template: "engineeringresumes",
    kind: "cv",
  })
  const [search, searchJobs] = useState("")
  const [before, setBefore] = useState<number>()
  const [selected, select] = useState<number[]>([])
  const [draft, edit] = useState("")
  const [preview, show] = useState<Document>()
  const [letterPdf, showLetterPdf] = useState(false)
  const [compare, showCompare] = useState<Document>()
  const [downloadError, setDownloadError] = useState<Error>()
  const cache = useQueryClient()
  const history = useQuery({
    queryKey: ["documents", before],
    queryFn: async (): Promise<Document[]> =>
      (await profileRequest("/documents" + (before ? "?before=" + before : ""))).json(),
    retry: false,
  })
  const jobs = useQuery({
    queryKey: ["discovery", "studio", search],
    queryFn: () => discover<{ items: Listing[] }>("/jobs?size=20&q=" + encodeURIComponent(search)),
    enabled: history.isSuccess,
  })
  const preference = useQuery({
    queryKey: ["discovery", "cv-provider"],
    queryFn: () => discover<{ provider: "codex" | "ollama" | "template" }>("/agent/provider"),
    enabled: history.isSuccess,
    retry: false,
  })
  const provider = preference.data?.provider
  const prepared = useMutation({
    retry: false,
    mutationFn: async (path: string): Promise<Draft> => (await send(path, options)).json(),
    onSuccess: (data) => {
      select(data.selected)
      edit(data.draft ?? "")
    },
  })
  const save = useMutation({
    mutationFn: async (): Promise<Document> =>
      (
        await send("", {
          ...options,
          revision: prepared.data?.revision,
          entries: selected,
          draft: options.kind === "cv" ? null : draft,
        })
      ).json(),
    onSuccess: (doc) => {
      showLetterPdf(false)
      show(doc)
      setBefore(undefined)
      void cache.invalidateQueries({ queryKey: ["documents"] })
    },
  })
  const remove = useMutation({
    mutationFn: (doc: Document) => send("/" + doc.id + "/delete", {}),
    onSuccess: (_, doc) => {
      if (preview?.id === doc.id) show(undefined)
      if (compare?.id === doc.id) showCompare(undefined)
      setBefore(undefined)
      void cache.invalidateQueries({ queryKey: ["documents"] })
    },
  })
  function update<K extends keyof Options>(key: K, value: Options[K]) {
    configure({ ...options, [key]: value })
    prepared.reset()
    save.reset()
  }
  function move(id: number, neighbor: number) {
    const next = [...selected]
    const index = selected.indexOf(id)
    const target = selected.indexOf(neighbor)
    next[index] = neighbor
    next[target] = id
    select(next)
  }
  if (history.error instanceof ProfileError && history.error.status === 401)
    return (
      <Card className="panel">
        <ErrorMessage error={history.error} />
      </Card>
    )
  return (
    <div className="profile discovery studio-layout">
      <Card className="panel studio-create">
      <h2>Create a document</h2>
        <fieldset disabled={prepared.isPending || save.isPending}>
          <div className="discovery-fields">
            <label>
              Find an internship
              <Input maxLength={150} value={search} onChange={(e) => searchJobs(e.target.value)} />
            </label>
            <label>
              Internship
              <NativeSelect
                value={options.job_id ?? ""}
                onChange={(e) => update("job_id", Number(e.target.value) || null)}
              >
                <NativeSelectOption value="">Master document</NativeSelectOption>
                {options.job_id && !jobs.data?.items.some((j) => j.id === options.job_id) && (
                  <NativeSelectOption value={options.job_id}>Internship #{options.job_id}</NativeSelectOption>
                )}
                {jobs.data?.items.map((j) => (
                  <NativeSelectOption key={j.id} value={j.id}>
                    {j.title} · {j.company}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </label>
            <label>
              Document
              <NativeSelect value={options.kind} onChange={(e) => update("kind", e.target.value)}>
                <NativeSelectOption value="cv">CV</NativeSelectOption>
                <NativeSelectOption value="letter">Motivation letter</NativeSelectOption>
                <NativeSelectOption value="email">Application email</NativeSelectOption>
              </NativeSelect>
            </label>
            <label>
              Language
              <NativeSelect value={options.language} onChange={(e) => update("language", e.target.value)}>
                <NativeSelectOption value="en">English</NativeSelectOption>
                <NativeSelectOption value="fr">Français</NativeSelectOption>
              </NativeSelect>
            </label>
            {options.kind === "cv" && (
              <label>
                Template
                <NativeSelect value={options.template} onChange={(e) => update("template", e.target.value)}>
                  <NativeSelectOption value="latex-ats">LaTeX · ATS single column</NativeSelectOption>
                  <NativeSelectOption value="engineeringresumes">Engineering Resumes</NativeSelectOption>
                  <NativeSelectOption value="engineeringresumes-compact">Engineering Resumes · Compact</NativeSelectOption>
                </NativeSelect>
              </label>
            )}
          </div>
          {options.kind === "email" && (
            <fieldset>
              <legend>Intended attachments</legend>
              {(["cv", "letter"] as const).map((kind) => (
                <label key={kind}>
                  <input type="checkbox" checked={options.attachments?.includes(kind) ?? false}
                    onChange={(e) => update("attachments", e.target.checked
                      ? [...(options.attachments ?? []), kind]
                      : options.attachments?.filter((item) => item !== kind))} />
                  {kind === "cv" ? "CV" : "Motivation letter"}
                </label>
              ))}
            </fieldset>
          )}
          <Button onClick={() => prepared.mutate("/draft")}>Prepare draft</Button>
          {options.kind === "cv" && options.job_id !== null && provider === "codex" && <>
            <p>Codex sends the job title, a description excerpt and verified skills and work evidence to OpenAI. Uses ChatGPT allowance on a cache miss. Review the proposed facts before saving.</p>
            <Button type="button" onClick={() => prepared.mutate("/codex-draft")}>Tailor CV with Codex</Button>
          </>}
          {options.kind === "cv" && options.job_id !== null && provider === "ollama" && <>
            <p>Ollama ranks the locally filtered shortlist. Verified draft facts are kept for review before saving.</p>
            <Button type="button" onClick={() => prepared.mutate("/ollama-draft")}>Tailor CV with Ollama</Button>
          </>}
          {options.kind === "cv" && <p><Link to="/settings">CV provider settings</Link> · Prepare draft always uses local rules.</p>}
          {preference.error && <ErrorMessage error={preference.error} />}
        </fieldset>
        {jobs.error && <ErrorMessage error={jobs.error} />}
        {prepared.error && <ErrorMessage error={prepared.error} />}
        {prepared.data && (
          <section>
            {options.kind === "cv" ? (
              <>
                <h3>Edit CV content</h3>
                <p>
                  Choose verified entries and order them within each section. Edit fact wording in{" "}
                  <Link to={`/profile?wording=${options.language}#localization`}>Localized wording review</Link>.
                </p>
                {!!prepared.data.language_review?.length && (
                  <p role="status">Review ambiguous spoken-language entries in <Link to="/profile">My profile</Link>. They are excluded from the spoken-language section.</p>
                )}
                <fieldset className="cv-selection" disabled={save.isPending}>
                  {([
                    ["Contact and profile", ["name", "email", "phone", "location", "website", "summary"]],
                    ["Professional experience", ["experience"]],
                    ["Projects", ["project"]],
                    ["Technical skills", ["skill", "framework", "programming"]],
                    ["Education and certifications", ["education", "certification"]],
                    ["Languages", ["language"]],
                  ] as [string, string[]][]).map(([label, sections]) => {
                    const rows = prepared.data.entries.filter(row => sections.includes(row.section))
                    const indexed = new Map(rows.map(row => [row.id, row]))
                    const included = selected.filter(id => indexed.has(id))
                    const excluded = rows.filter(row => !selected.includes(row.id))
                    if (!rows.length) return null
                    const entry = (row: ProfileItem, index = -1) => {
                      const siblings = included.filter(id => indexed.get(id)?.section === row.section)
                      const position = siblings.indexOf(row.id)
                      const reason = prepared.data?.reasons?.[row.id]
                      return <div key={row.id} className="cv-selection-row">
                        <label><input type="checkbox" checked={index >= 0}
                          onChange={event => select(event.target.checked ? [...selected, row.id] : selected.filter(id => id !== row.id))} />
                          <span>{row.value}{reason && <small>{reason}</small>}
                            {index >= 0 && prepared.data?.localization_review?.includes(row.id) &&
                              <small><Link to={`/profile?wording=${options.language}#localization-${row.id}`}>Review wording for this entry</Link></small>}</span>
                        </label>
                        {index >= 0 && <div className="cv-order">
                          <Button disabled={position === 0} onClick={() => move(row.id, siblings[position - 1])} aria-label={"Move up " + row.value}>↑</Button>
                          <Button disabled={position === siblings.length - 1} onClick={() => move(row.id, siblings[position + 1])} aria-label={"Move down " + row.value}>↓</Button>
                        </div>}
                      </div>
                    }
                    return <details key={String(label)} open={included.length > 0}>
                      <summary>{label} · {included.length} selected</summary>
                      {included.map((id, index) => entry(indexed.get(id)!, index))}
                      {!!excluded.length && <details><summary>Add from {excluded.length} other verified entries</summary>
                        {excluded.map(row => entry(row))}
                      </details>}
                    </details>
                  })}
                </fieldset>
              </>
            ) : (
              <>
                {!!prepared.data.draft_warnings?.length && <div role="status">
                  <strong>Incomplete draft</strong>
                  <ul>{prepared.data.draft_warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>
                  <Link to={`/profile?wording=${options.language}#localization`}>Review localized contributions</Link>
                </div>}
                <label>
                Edit draft
                <Textarea
                  rows={14}
                  value={draft}
                  maxLength={10000}
                  onChange={(e) => edit(e.target.value)}
                />
                </label>
              </>
            )}
            <Button
              className="primary"
              disabled={save.isPending || prepared.isPending || (options.kind !== "cv" && !draft.trim())}
              onClick={() => save.mutate()}
            >
              {save.isPending
                ? "Generating…"
                : options.kind === "cv"
                  ? options.job_id
                    ? "Generate tailored CV"
                    : "Generate master CV"
                  : "Save draft version"}
            </Button>
          </section>
        )}
        {save.error && <ErrorMessage error={save.error} />}
      </Card>
      <div className="studio-secondary"><Card className="panel">
        <h2>Document history</h2>
        {history.error && <ErrorMessage error={history.error} />}
        {history.isPending && <p>Loading history…</p>}
        {history.data?.length === 0 && <p>No documents on this page.</p>}
        {history.data?.map((doc) => (
          <article key={doc.id}>
            <b>
              {doc.kind.toUpperCase()} · {doc.language.toUpperCase()} · Version {doc.version} ·{" "}
              {doc.job_id ? <Link to={"/jobs/" + doc.job_id}>Internship #{doc.job_id}</Link> : "Master"}
            </b>
            {doc.created && <p><small>Saved <DateTime value={doc.created} relative assumeUTC /></small></p>}
            <div className="profile-actions">
              <Button
                onClick={() => {
                  showLetterPdf(false)
                  show(doc)
                  showCompare(undefined)
                }}
              >
                Preview
              </Button>
              <Button disabled={!preview || preview.id === doc.id} onClick={() => showCompare(doc)}>
                Compare
              </Button>
              <Button
                onClick={() => {
                  setDownloadError(undefined)
                  void downloadProfileFile(
                    "/documents/" + doc.id + "/file?download=true",
                    doc.kind +
                      "-" +
                      doc.language +
                      "-v" +
                      doc.version +
                      (doc.kind === "cv" ? ".pdf" : ".txt"),
                  ).catch(setDownloadError)
                }}
              >
                Download
              </Button>
              {doc.kind === "letter" && <>
                <Button onClick={() => {showLetterPdf(true); show(doc); showCompare(undefined)}}>Preview letter PDF</Button>
                <Button onClick={() => {
                  setDownloadError(undefined)
                  void downloadProfileFile(
                    "/documents/" + doc.id + "/file?format=pdf&download=true",
                    "letter-" + doc.language + "-v" + doc.version + ".pdf",
                  ).catch(setDownloadError)
                }}>Download letter PDF</Button>
              </>}
              <Button
                disabled={remove.isPending}
                onClick={() => {
                  if (window.confirm("Delete this document version?")) remove.mutate(doc)
                }}
              >
                Delete
              </Button>
            </div>
          </article>
        ))}
        {downloadError && <ErrorMessage error={downloadError} />}
        {remove.error && <ErrorMessage error={remove.error} />}
        <div className="profile-actions">
          {before && <Button onClick={() => setBefore(undefined)}>Latest versions</Button>}
          {history.data?.length === 20 && (
            <Button onClick={() => setBefore(history.data?.at(-1)?.id)}>Older versions</Button>
          )}
        </div>
      </Card>
      <WritingPreferences /></div>
      {preview && (
        <Card className="panel studio-preview">
          <div className="discovery-fields">
            <Preview key={preview.id + ":" + letterPdf} doc={preview} pdf={preview.kind === "cv" || letterPdf} />
            {compare && <Preview key={compare.id} doc={compare} />}
          </div>
        </Card>
      )}
    </div>
  )
}
