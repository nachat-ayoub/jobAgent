import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { useState, type FormEvent } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { SectionHeader } from "@/components/ui/workspace"
import { discover, type Listing } from "@/lib/discovery"

export function OpportunityEnrichment({ job }: { job: Listing }) {
  const [open, setOpen] = useState(false)
  const cache = useQueryClient()
  const refresh = () => cache.invalidateQueries({ queryKey: ["discovery"] })
  const save = useMutation({
    mutationFn: (body: object) => discover("/jobs/" + job.id + "/enrich", body),
    onSuccess: () => { void refresh(); setOpen(false); analyze.mutate() },
  })
  const analyze = useMutation({
    mutationFn: () => discover("/jobs/" + job.id + "/analyze", {}),
    onSettled: refresh,
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const value = (key: string) => String(data.get(key) ?? "").trim()
    const description = value("description")
    save.mutate({
      title: value("title"), company: value("company") || null, location: value("location") || null,
      employer_url: value("employer_url") || null, requisition: value("requisition") || null,
      published: value("published") || null, duration_months: value("duration_months") ? Number(value("duration_months")) : null,
      ...(description ? { description } : {}),
    })
  }
  return <Card className="panel" id="job-enrichment">
    <SectionHeader title="Employer information" action={<Button type="button" aria-expanded={open}
      onClick={() => setOpen(!open)}>{open ? "Close editor" : job.description_is_snippet || !job.description ? "Complete posting & update score" : "Enrich opportunity"}</Button>} />
    {open && <form onSubmit={submit}>
      <p>Open the employer’s posting and add the details you confirmed. Saving updates your fit score locally and keeps the original provider text.</p>
      <div className="discovery-fields">
        <label>Official employer URL<Input name="employer_url" type="url" maxLength={2048} defaultValue={job.employer_url ?? ""} /></label>
        <label>Employer requisition ID<Input name="requisition" maxLength={40} defaultValue={job.requisition ?? ""} /></label>
        <label>Job title<Input name="title" required maxLength={300} defaultValue={job.title} /></label>
        <label>Employer<Input name="company" maxLength={200} defaultValue={job.company} /></label>
        <label>Location<Input name="location" maxLength={200} defaultValue={job.location} /></label>
        <label>Confirmed publication date<Input name="published" type="date" defaultValue={job.published ?? ""} /></label>
        <label>Duration (months)<Input name="duration_months" type="number" min={1} max={36} defaultValue={job.duration_months ?? ""} /></label>
      </div>
      <label>Full employer description<Textarea name="description" rows={8} maxLength={30000}
        defaultValue={job.description_source === "owner" ? job.description : ""} /></label>
      <Button className="primary" disabled={save.isPending}>{save.isPending ? "Saving…" : "Save employer information"}</Button>
    </form>}
    {save.isSuccess && <div className="toolbar"><p role="status">{analyze.isPending ? "Employer information saved. Updating fit estimate…" : analyze.isSuccess ? "Employer information saved and fit estimate updated." : "Employer information saved."}</p>
      <Button type="button" disabled={analyze.isPending} onClick={() => analyze.mutate()}>{analyze.isPending ? "Analyzing…" : "Reanalyze opportunity"}</Button></div>}
    {(save.error || analyze.error) && <p role="alert">{(save.error ?? analyze.error)?.message}</p>}
  </Card>
}
