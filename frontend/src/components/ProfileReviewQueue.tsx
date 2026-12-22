import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useEffect, useRef, useState } from "react"
import { Card } from "@/components/ui/card"
import { Badge } from "@/components/ui/workspace"
import { profileRequest, type ProfileData, type ProfileItem, type ReviewStatus, type Section } from "@/lib/profile"

const statuses: Record<ReviewStatus, string> = {
  ready: "New fact", equivalent: "Equivalent verified fact", partial: "Partial evidence",
  duplicate: "Duplicate proposal", conflict: "Possible conflict", invalid: "Invalid fragment",
  needs_review: "Unclassified or incomplete",
}
const pageSize = 10

type Batch = { revision: number; ids: number[] }
type Work = (work: () => Promise<void | string>, message: string) => Promise<void>

function post(path: string, batch: Batch & { preview_token?: string }) {
  return profileRequest("/proposals/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(batch),
  })
}

function RejectPreview({items, close, confirm, busy}: {
  items: ProfileItem[]; close: () => void; confirm: () => void; busy: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog className="profile-dialog" aria-labelledby="rejection-title" ref={dialog}
    onCancel={event => { event.preventDefault(); if (!busy) close() }}>
    <h2 id="rejection-title">Preview proposal rejection</h2>
    <p>Reject these {items.length} pending proposals? Verified entries and source files will be kept.</p>
    <ul className="profile-rejection-list">{items.map(item => <li key={item.id}>
      <strong>{item.value}</strong><small>{statuses[item.status ?? "needs_review"]} · {item.source}</small>
    </li>)}</ul>
    <div className="profile-actions"><Button type="button" autoFocus disabled={busy} onClick={close}>Cancel</Button>
      <Button type="button" disabled={busy} onClick={confirm}>Reject {items.length} selected</Button></div>
  </dialog>
}

export function ProfileReviewQueue({data, sections, busy, perform, edit}: {
  data: ProfileData; sections: Section[]; busy: boolean; perform: Work; edit: (item: ProfileItem) => void
}) {
  const [search, setSearch] = useState("")
  const [category, setCategory] = useState("")
  const [status, setStatus] = useState("")
  const [page, setPage] = useState(0)
  const [selection, setSelection] = useState({ revision: data.revision, ids: [] as number[] })
  const [preview, setPreview] = useState<{ batch: Batch; items: ProfileItem[]; preview_token: string }>()
  const selected = selection.revision === data.revision ? selection.ids : []
  const sectionByKey = new Map(sections.map(section => [section.key, section]))
  const entries = new Map(data.entries.map(item => [item.id, item]))
  const categoryOf = (item: ProfileItem) => sectionByKey.get(item.section)?.group ?? "Unclassified"
  const categories = [...new Set(data.proposals.map(categoryOf))].sort()
  const statusOf = (item: ProfileItem) => item.status ?? "needs_review"
  const cleanable = data.proposals.filter(item => ["invalid", "equivalent"].includes(statusOf(item)))
  const fold = (value: string) => value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase()
  const term = fold(search.trim())
  const results = data.proposals.filter(item =>
    (!category || categoryOf(item) === category) && (!status || statusOf(item) === status) &&
    (!term || fold([item.value, item.source, ...Object.values(item.fields),
      ...(item.matches ?? []).map(id => entries.get(id)?.value ?? "")].join(" ")).includes(term)))
  const currentPage = Math.min(page, Math.max(0, Math.ceil(results.length / pageSize) - 1))
  const visible = results.slice(currentPage * pageSize, (currentPage + 1) * pageSize)
  const ready = data.proposals.filter(item => item.status === "ready")
  const readySelected = selected.filter(id => ready.some(item => item.id === id))
  const allVisibleSelected = visible.length > 0 && visible.every(item => selected.includes(item.id))

  function select(ids: number[]) {
    setSelection({ revision: data.revision, ids })
  }

  function previewRejection(ids: number[]) {
    const batch = { revision: data.revision, ids }
    void perform(async () => {
      const result: { items: ProfileItem[]; preview_token: string } = await (await post("reject/preview", batch)).json()
      setPreview({ batch, ...result })
    }, "")
  }

  function approve(ids: number[], confirmBatch = true) {
    if (busy || !ids.length || !ids.every(id => ready.some(item => item.id === id))) return
    if (confirmBatch && !window.confirm(`Approve ${ids.length} new proposals as verified entries?`)) return
    void perform(async () => { await post("approve", { revision: data.revision, ids }) }, confirmBatch ? "Ready proposals approved" : "Proposal accepted")
  }

  return <Card className="panel profile-review">
    <header><h2>Review queue</h2><Badge tone={data.proposals.length ? "warning" : "neutral"}>{data.proposals.length} pending</Badge></header>
    {data.proposals.length > 0 ? <>
      <p>Accept saves a ready new fact immediately. Use Edit to review or change a proposal, including conflicts and incomplete facts.</p>
      <div className="profile-review-filters">
        <label>Search proposals<Input type="search" value={search} onChange={event => { setSearch(event.target.value); setPage(0) }} /></label>
        <label>Category<NativeSelect value={category} onChange={event => { setCategory(event.target.value); setPage(0) }}>
          <NativeSelectOption value="">All categories</NativeSelectOption>
          {categories.map(group => <NativeSelectOption key={group} value={group}>{group} ({data.proposals.filter(item => categoryOf(item) === group).length})</NativeSelectOption>)}
        </NativeSelect></label>
        <label>Review status<NativeSelect value={status} onChange={event => { setStatus(event.target.value); setPage(0) }}>
          <NativeSelectOption value="">All statuses</NativeSelectOption>
          {Object.entries(statuses).map(([value, label]) => <NativeSelectOption key={value} value={value}>{label}</NativeSelectOption>)}
        </NativeSelect></label>
      </div>
      <div className="profile-actions">
        {visible.length > 0 && <label><input type="checkbox" checked={allVisibleSelected} disabled={busy} onChange={() => {
          const pageIds = visible.map(item => item.id)
          select(allVisibleSelected ? selected.filter(id => !pageIds.includes(id)) : [...new Set([...selected, ...pageIds])])
        }} /> Select this page</label>}
        <small>{selected.length} selected</small>
        {selected.length > 0 && <Button disabled={busy} onClick={() => select([])}>Clear selection</Button>}
        <Button disabled={busy || !selected.length} onClick={() => previewRejection(selected)}>Preview selected rejection</Button>
        {cleanable.length > 0 && <Button disabled={busy} onClick={() => previewRejection(cleanable.map(item => item.id))}>
          Preview suggested cleanup ({cleanable.length})
        </Button>}
        {readySelected.length > 0 && <Button disabled={busy} onClick={() => approve(readySelected)}>Approve selected new facts ({readySelected.length})</Button>}
        {ready.length > 0 && <Button disabled={busy} onClick={() => approve(ready.map(item => item.id))}>Approve all ready proposals ({ready.length})</Button>}
      </div>
      {!results.length && <p>No proposals match these filters.</p>}
      {visible.map(item => <article className="profile-proposal" key={item.id}>
        <div className="profile-proposal-header">
          <input type="checkbox" checked={selected.includes(item.id)} aria-label={`Select proposal ${item.value}`}
            disabled={busy} onChange={() => select(selected.includes(item.id) ? selected.filter(id => id !== item.id) : [...selected, item.id])} />
          <strong>{sectionByKey.get(item.section)?.label ?? "Unclassified"}</strong>
          <Badge tone={statusOf(item) === "conflict" ? "warning" : "neutral"}>{statuses[statusOf(item)]}</Badge>
          <small>{item.source}</small>
        </div>
        <div className="profile-proposal-values">
          <div><small>Proposed</small><p>{item.value}</p>
            {Object.entries(item.fields).map(([key, value]) => <details key={key}><summary>{sectionByKey.get(item.section)?.fields[key] ?? key}</summary><p>{value}</p></details>)}
          </div>
          {(item.matches ?? []).flatMap(id => {
            const entry = entries.get(id)
            return entry ? [<div key={id}><small>Verified</small><p>{entry.value}</p>
              {Object.entries(entry.fields).map(([key, value]) => <details key={key}><summary>{sectionByKey.get(entry.section)?.fields[key] ?? key}</summary><p>{value}</p></details>)}
            </div>] : []
          })}
        </div>
        <div className="profile-actions">
          {statusOf(item) === "ready" && <Button variant="default" disabled={busy} onClick={() => approve([item.id], false)}>Accept</Button>}
          <Button disabled={busy} onClick={() => edit(item)}>Edit</Button>
          <Button disabled={busy} onClick={() => previewRejection([item.id])}>Reject</Button>
        </div>
      </article>)}
      {results.length > pageSize && <div className="profile-actions">
        <Button disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>Previous</Button>
        <small>Page {currentPage + 1} of {Math.ceil(results.length / pageSize)}</small>
        <Button disabled={(currentPage + 1) * pageSize >= results.length} onClick={() => setPage(currentPage + 1)}>Next</Button>
      </div>}
    </> : <p>No information awaiting review.</p>}
    {preview && preview.batch.revision === data.revision && <RejectPreview items={preview.items} busy={busy}
      close={() => setPreview(undefined)} confirm={() => {
        const { batch, preview_token } = preview
        setPreview(undefined)
        void perform(async () => { await post("reject", { ...batch, preview_token }) }, "Selected proposals rejected")
      }} />}
  </Card>
}
