import { DiscoveryLogs } from "@/components/DiscoveryLogs"
import { ListingMatch } from "@/components/ListingMatch"
import { SectionNavigation } from "@/components/SectionNavigation"
import { SourceQuality } from "@/components/SourceQuality"
import { sourceReport, reasonInfo, qualityNote, rate } from "@/lib/source-quality"
import { DateTime } from "@/components/DateTime"
import { formatDateTime, formatWallTime, parseDateTime } from "@/lib/dates"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Switch } from "@/components/ui/switch"
import { ArrowUpRight, Bookmark, BookmarkCheck, ChevronLeft, Clock3, Compass, Copy, FileText, Grid2X2, Hourglass, List, LoaderCircle, Play, RotateCcw, ScanSearch, SlidersHorizontal, Square, X } from "lucide-react"
import { Badge, CompanyMark, DisclosureLabel, EmptyState, SectionHeader, Skeleton } from "@/components/ui/workspace"
import { OpportunityEnrichment } from "@/components/OpportunityEnrichment"
import { SearchHistoryTimestamp } from "@/components/SearchHistoryTimestamp"
import { TrackApplication } from "@/components/TrackApplication"
import { Fragment, useEffect, useRef, useState } from "react"
import { Link, useLocation, useSearchParams } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import {
  discover,
  type Filters,
  type Settings,
  type Listing,
  type Run,
  type Preset,
  type SourceStatus,
} from "@/lib/discovery"
import { ProfileError } from "@/lib/profile"
import { DiscoverySearchTemplates } from "@/components/DiscoverySearchTemplates"
import { applySearchTemplate, uniqueQueryLines, type SearchTemplate } from "@/lib/search-templates"
import { knownSources, orderedSourceEntries, readSourceSelection, saveSourceSelection } from "@/lib/source-selection"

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
function useAction() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown }) => discover(path, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["discovery"] }),
  })
}

const availabilityLabels = {
  closed: "Closed", open: "Verified open", potentially_stale: "Potentially stale", unverified: "Availability unverified",
}

function sourceName(source?: string) {
  return source ? ({ "linkedin-manual": "LinkedIn · manual", "indeed-manual": "Indeed · manual", manual: "Manual import", jooble: "Jooble Morocco", tavily: "Tavily · Web search", native_alerts: "Native job alerts", forvismazars: "Forvis Mazars", linkedin: "LinkedIn", indeed: "Indeed", zip_recruiter: "ZipRecruiter", glassdoor: "Glassdoor", google: "Google Jobs", bayt: "Bayt", naukri: "Naukri", bdjobs: "BDJobs", hellowork: "HelloWork", seek: "SEEK", wellfound: "Wellfound · manual / alerts", wellfound_direct: "Wellfound · authorized direct", indeed_direct: "Indeed Morocco · authorized direct" }[source] ??
    source[0].toUpperCase() + source.slice(1)) : "Source unspecified"
}

function EvidenceList({ items }: { items?: string[] }) {
  return items?.length ? <ul className="evidence-list">{items.map((item, index) => <li key={index}>{item}</li>)}</ul> :
    <p className="empty-copy">No evidence identified.</p>
}

function Compatibility({ label, value }: { label: string; value?: number | null }) {
  return <div className="compatibility">
    <span>{label}</span>
    {value == null ? <strong className="unscored">Not established</strong> : <>
      <strong>{value}<small>/100</small></strong>
      <meter min={0} max={100} value={value} aria-label={label} />
    </>}
  </div>
}

const jobSections = [["job-overview", "Overview"], ["job-duties", "Responsibilities"], ["job-fit", "Evidence"], ["job-eligibility", "Eligibility"], ["job-preparation", "Preparation"], ["job-original", "Description"]] as const

export function JobDetails({ id }: { id: string }) {
  const query = useQuery({
    queryKey: ["discovery", "detail", id],
    queryFn: () => discover<Listing>("/jobs/" + id),
    retry: false,
    refetchInterval: (query) => query.state.data?.analysis ? 30000 : 15000,
  })
  const action = useAction()
  if (query.error) return <Failure error={query.error} />
  if (!query.data) return <Card className="panel"><Skeleton label="Loading opportunity" /></Card>
  const job = query.data
  const analysis = job.analysis
  const contract = job.contract_kind === "fulltime" ? "Full-time" : job.contract_kind === "junior_fulltime" ? "Junior full-time" : /\bpfe\b/i.test(job.title) ? "Stage PFE" : /\b(?:alternance|apprentice)\b/i.test(job.title) ? "Apprenticeship" :
    /\b(?:stage|stagiaire|intern|internship)\b/i.test(job.title) ? "Internship" : "Contract unspecified"
  return (
    <div className="profile discovery job-details">
      <Link className="back-link" to="/discovery"><ChevronLeft size={16} aria-hidden="true" /> Internship discovery</Link>
      {job.eligibility_review && <Card className="panel"><Badge tone="warning">Eligibility review</Badge><p>{eligibilityReasons(job)}. Confirm the criteria against the employer posting and update the evidence below. This opportunity is not a confirmed match.</p></Card>}
      <Card className="panel job-hero">
        <div className="job-hero-content">
          <CompanyMark name={job.company} source={job.source} />
          <div><div className="toolbar"><Badge>{contract}</Badge><Badge tone={job.availability === "closed" || job.freshness === "stale" ? "warning" : "neutral"} dot>{availabilityLabels[job.availability ?? "unverified"]}</Badge></div>
            <h1>{job.title}</h1>
            <p className="company-line">{job.company || "Employer unspecified"} <span>·</span> {job.location || "Location unspecified"}</p>
          </div>
        </div>
        <dl className="job-facts">
          <div><dt>Discovered</dt><dd><DateTime value={job.discovered_at} relative /></dd></div>
          <div><dt>Published</dt><dd><DateTime value={job.published} /></dd></div>
          <div><dt>Source</dt><dd>{sourceName(job.source)}</dd></div>
          <div><dt>Last seen in source</dt><dd><DateTime value={job.last_seen} relative fallback="Unverified" /></dd></div>
          <div><dt>Availability checked</dt><dd><DateTime value={job.availability_verified_at} relative />{job.availability_source ? ` · ${job.availability_source === "owner" ? "Owner review" : sourceName(job.availability_source)}` : ""}</dd></div>
          {job.original_company && job.original_company !== job.company && <div><dt>Employer label from source</dt><dd>{job.original_company}</dd></div>}
          {job.jooble_updated && <div><dt>Updated by Jooble</dt><dd>{job.jooble_updated_local
            ? <span title={job.jooble_updated}>{formatWallTime(job.jooble_updated)}</span> : <DateTime value={job.jooble_updated} relative />}</dd></div>}
          {job.jooble_origin && <div><dt>Original source reported by Jooble</dt><dd>{job.jooble_origin}</dd></div>}
          {job.requisition && <div><dt>Employer reference</dt><dd>{job.requisition}</dd></div>}
          {job.duration_months && <div><dt>Confirmed duration</dt><dd>{job.duration_months} months</dd></div>}
          <div><dt>Workplace</dt><dd>{analysis?.workplace || "Unspecified"}</dd></div>
        </dl>
        <div className="toolbar">
          {(job.employer_url || job.url) && <a className="button primary" href={job.employer_url || job.url} target="_blank" rel="noopener noreferrer">
            {job.employer_url ? "Open employer posting" : job.source === "jooble" ? "Open Jooble listing" : job.source === "remotive" ? "Open Remotive listing" : "Original application link"} <ArrowUpRight size={16} aria-hidden="true" />
          </a>}
          {job.jooble_url && (job.source !== "jooble" || job.employer_url) && <a className="button" href={job.jooble_url} target="_blank" rel="noopener noreferrer">Also listed on Jooble</a>}
          {job.availability !== "closed" && <TrackApplication job={id}/>}
          <Button disabled={action.isPending || (job.availability === "closed" && job.state !== "shortlisted")} onClick={() => action.mutate({
            path: "/jobs/" + id + "/state", body: { state: job.state === "shortlisted" ? "discovered" : "shortlisted" },
          })}><Bookmark size={15} aria-hidden="true" />{job.state === "shortlisted" ? "Remove from saved" : "Save"}</Button>
          <Link className="button" to={"/cv-studio?job=" + id}><FileText size={16} aria-hidden="true"/>Create tailored CV</Link>
          <details className="job-more"><summary>More actions</summary><div className="toolbar">
            <Button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/state", body: { state: job.state === "dismissed" ? "discovered" : "dismissed" },
            })}>{job.state === "dismissed" ? "Restore" : "Dismiss"}</Button>
            <Button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/availability", body: { unavailable: true },
            })}>Confirm closed</Button>
            <Button disabled={action.isPending} onClick={() => {
              if (window.confirm("Have you checked that the original posting is currently accepting applications?")) {
                action.mutate({ path: "/jobs/" + id + "/availability", body: { unavailable: false } })
              }
            }}>Confirm open from original posting</Button>
          </div></details>
        </div>
        {action.error && <Failure error={action.error} />}
      </Card>

      <OpportunityEnrichment job={job} />
      {!!job.duplicate_candidates?.length && <Card className="panel">
        <SectionHeader title="Duplicate review" description="Link records for notification deduplication. Each record keeps its application history and decisions." />
        <ul className="evidence-list">{job.duplicate_candidates.map(candidate => <li key={candidate.id}>
          <Link to={"/jobs/" + candidate.id}>{candidate.title}</Link>
          <p>{sourceName(candidate.source)} · {candidate.location} · {candidate.reason}</p>
          <div className="toolbar"><Badge>{candidate.status === "confirmed" ? "Same opportunity" :
            candidate.status === "separate" ? "Kept separate" : "Possible duplicate"}</Badge>
            {candidate.status !== "confirmed" && <Button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/duplicate-review", body: { job_id: candidate.id, same_opportunity: true },
            })}>Confirm same opportunity</Button>}
            {candidate.status !== "separate" && <Button disabled={action.isPending} onClick={() => action.mutate({
              path: "/jobs/" + id + "/duplicate-review", body: { job_id: candidate.id, same_opportunity: false },
            })}>Keep separate</Button>}
          </div>
        </li>)}</ul>
      </Card>}
      {analysis && <SectionNavigation sections={jobSections} className="section-links" label="Opportunity sections"/>}
      <Card className="panel" tabIndex={-1} id="job-overview">
        <SectionHeader title="Opportunity analysis" description={analysis?.assessment_scope} action={
          <Button className="secondary" disabled={action.isPending} onClick={() => action.mutate({
            path: "/jobs/" + id + "/analyze", body: {},
          })}><ScanSearch size={16} aria-hidden="true" />
            {action.isPending ? "Working…" : analysis ? "Refresh analysis" : "Analyze job"}
          </Button>
        } />
        {job.description_is_snippet && <p className="empty-copy">{job.source === "tavily" ? "Tavily supplied an indexed excerpt; freshness, location and employment details need independent review. Open the original listing." : "The provider supplied an excerpt. Check the full listing for mandatory qualifications and academic eligibility."}</p>}
        {analysis ? <>
          <h3 className="match-title">{analysis.fit_estimate != null ? `Fit estimate · ${analysis.fit_estimate}/100` : analysis.score != null ? `Match · ${analysis.score}/100` : "Needs posting details"}</h3>
          {analysis.fit_status === "provisional" && <Badge tone="warning">Provisional · verify before applying</Badge>}
          {analysis.fit_confidence != null && <p className="empty-copy">Evidence confidence: {analysis.fit_confidence}% coverage. A fit estimate compares observable requirements and verified transferable skills, moderating extreme scores when coverage is low. It is not a probability of getting hired.</p>}
          {analysis.score != null && analysis.fit_estimate != null && analysis.score !== analysis.fit_estimate && <p className="empty-copy">Strict evidence score: {analysis.score}/100. Used by strict match filtering and high-match notifications.</p>}
          {analysis.priority_label && <Badge tone={analysis.priority_label === "Strong opportunity" ? "success" :
            analysis.priority_label === "Confirmed incompatibility" ? "warning" : "neutral"}>{analysis.priority_label}</Badge>}
          {analysis.recommendation && <p>{analysis.recommendation}</p>}
          <div className="compatibility-grid">
            <Compatibility label="Technical compatibility" value={analysis.technical_score} />
            <Compatibility label="Role evidence" value={analysis.role_score} />
            <Compatibility label="Evidence coverage" value={analysis.evidence_coverage} />
            <div className="compatibility"><span>Eligibility</span><strong className="unscored">{analysis.eligibility}</strong></div>
          </div>
          <p className="empty-copy">{analysis.basis}</p>
          {analysis.coverage_counts && analysis.coverage_counts.extracted > 0 && <p className="empty-copy">
            Evidence resolved for {analysis.coverage_counts.compared} of {analysis.coverage_counts.extracted} extracted criteria.
          </p>}
          <details className="inline-disclosure"><summary><DisclosureLabel>How this assessment was made</DisclosureLabel></summary>
            <p>{analysis.method ?? analysis.status}</p>
            <p>Technical compatibility covers named qualifications. Role evidence covers work and competency topics relevant to this posting.</p>
          </details>
          {!!analysis.summary?.length && <div className="evidence-section"><h3>Posting summary</h3><EvidenceList items={analysis.summary} /></div>}
        </> : <EmptyState icon={ScanSearch} title={job.analysis_state === "stale" ? "Analysis needs a refresh" : "Analysis pending"}
          description={job.analysis_stale_reason ?? "Analyze the posting to compare it with your verified experience."} />}
        {job.previous_analysis && <details className="inline-disclosure"><summary><DisclosureLabel>Previous assessment</DisclosureLabel></summary>
          <p>{job.previous_analysis.recommendation ?? job.previous_analysis.basis}</p>
          <EvidenceList items={job.previous_analysis.required_gaps} />
        </details>}
      </Card>

      {analysis && <>
        <div className="detail-grid">
          <Card className="panel" tabIndex={-1} id="job-duties">
            <SectionHeader title="Responsibilities" /><EvidenceList items={analysis.responsibilities} />
            <div className="evidence-section"><h3>Required technical qualifications</h3>
              {analysis.required_skills?.length ? <EvidenceList items={analysis.required_skills} /> : <p>No named technical prerequisites extracted.</p>}
            </div>
            <div className="evidence-section"><h3>Preferred qualifications</h3><EvidenceList items={analysis.preferred_skills} /></div>
            {!!analysis.work_technologies?.length && <div className="evidence-section">
              <h3>Technologies mentioned in the work</h3><EvidenceList items={analysis.work_technologies} />
            </div>}
            {!!analysis.competency_fit?.length && <div className="evidence-section"><h3>Broader competencies</h3>
              <ul className="evidence-list">{analysis.competency_fit.map(item => <li key={item.topic}>
                <strong>{item.topic}</strong> · {item.category.toLowerCase()} · {item.scope.replaceAll("_", " ")}
                {item.candidate && <p>{item.candidate}</p>}<p>{item.job_excerpt}</p>
              </li>)}</ul>
            </div>}
            {!!analysis.requirements?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Original requirement excerpts</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.requirements.map(label =>
                <li key={label}><strong>{label}</strong>{analysis.supporting?.[label] && <p>{analysis.supporting[label]}</p>}</li>)}</ul>
            </details>}
          </Card>
          <Card className="panel" tabIndex={-1} id="job-fit">
            <SectionHeader title="Candidate evidence" />
            <div className="evidence-section"><h3>Verified matching skills</h3><EvidenceList items={analysis.matching} /></div>
            <div className="evidence-section"><h3>Transferable skills</h3><EvidenceList items={analysis.transferable} /></div>
            <div className="evidence-section"><h3>Missing or unverified qualifications</h3><EvidenceList items={analysis.required_gaps ?? analysis.missing} />
              {!!analysis.required_competency_gaps?.length && <><h3>Required competencies to confirm</h3><EvidenceList items={analysis.required_competency_gaps} /></>}
              {!!analysis.preferred_gaps?.length && <><h3>Preferred skills to verify</h3><EvidenceList items={analysis.preferred_gaps} /></>}
            </div>
            <div className="evidence-section"><h3>Relevant projects and experience</h3>
              {analysis.candidate_examples?.length ? <ul className="evidence-list">{analysis.candidate_examples.map((item, index) =>
                <li key={item.name + index}><strong>{item.name}</strong> · {item.section === "experience" ? "Professional experience" : "Project"} · {item.scope.replaceAll("_", " ")}
                  {item.topics.length > 0 && <small>{item.topics.join(", ")}</small>}<p>{item.excerpt}</p>
                </li>)}</ul> : <EvidenceList items={[...analysis.projects, ...analysis.experience]} />}
            </div>
            {!!analysis.role_evidence?.length && <details className="inline-disclosure"><summary><DisclosureLabel>How evidence relates to the job</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.role_evidence.map((item) => <li key={item.topic}>
                <strong>{item.topic}</strong> · {item.scope.replaceAll("_", " ")}
                {item.candidate && <p>{item.candidate} · {item.candidate_excerpt}</p>}
                <p>{item.job_excerpt}</p>{item.note && <p>{item.note}</p>}
              </li>)}</ul>
            </details>}
            {!!analysis.technical_groups?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Technical comparisons</DisclosureLabel></summary>
              <ul className="evidence-list">{analysis.technical_groups.map(item => <li key={item.category + item.label}>
                <strong>{item.label}</strong> · {item.category.toLowerCase()} · {item.status}<p>{item.excerpt}</p>
              </li>)}</ul>
            </details>}
          </Card>
          <Card className="panel" tabIndex={-1} id="job-eligibility">
            <SectionHeader title="Eligibility and open questions" />
            {Object.keys(analysis.conditions ?? {}).length ? <ul className="evidence-list">{Object.entries(analysis.conditions ?? {}).map(([label, state]) =>
              <li key={label}>{label} · <Badge tone={state === "supported" ? "success" : "warning"}>{state === "unknown" ? "Needs confirmation" : state === "potential" ? "Potentially relevant education · confirm level" : state}</Badge></li>)}</ul> : <p className="empty-copy">Academic eligibility, start date, or duration may need confirmation.</p>}
            {analysis.geography && <p>{analysis.geography}</p>}
            <EvidenceList items={analysis.unknown} />
            {!!analysis.apply?.length && <><h3>Reasons to consider</h3><EvidenceList items={analysis.apply} /></>}
            {!!analysis.skip?.length && <><h3>Concerns to review</h3><EvidenceList items={analysis.skip} /></>}
            {!!analysis.evidence?.length && <details className="inline-disclosure"><summary><DisclosureLabel>Verified evidence notes</DisclosureLabel></summary><EvidenceList items={analysis.evidence} /></details>}
          </Card>
          <Card className="panel" tabIndex={-1} id="job-preparation">
            <SectionHeader title="Prepare your application" />
            <div className="evidence-section"><h3>CV adjustments</h3><EvidenceList items={analysis.adjustments} /></div>
            <div className="evidence-section"><h3>Motivation letter talking points</h3><EvidenceList items={analysis.talking_points} /></div>
            <div className="evidence-section"><h3>Interview preparation</h3><EvidenceList items={analysis.learning_points} /></div>
            {!!analysis.highlights?.length && <><h3>Previously selected requirements</h3><EvidenceList items={analysis.highlights} /></>}
          </Card>
        </div>
      </>}
      <Card className="panel" tabIndex={-1} id="job-original">
        <SectionHeader title={job.description_is_snippet ? "Provider excerpt" : job.description_source === "owner" ? "Employer description supplied by you" : "Job description"}
          description={job.enriched_at ? "Owner-reviewed information saved " + formatDateTime(parseDateTime(job.enriched_at)) : undefined} />
        <p className="posting-text">{job.description || "Use Enrich opportunity to add the employer’s description."}</p>
        {job.original_description && !job.description_is_snippet && job.original_description !== job.description && job.description_source === "owner" &&
          <details className="inline-disclosure"><summary><DisclosureLabel>Original provider text</DisclosureLabel></summary>
            <p className="posting-text">{job.original_description}</p>
          </details>}
      </Card>
    </div>
  )
}

function SearchForm({
  settings,
  running,
  onStart,
}: {
  settings: Settings
  running: boolean
  onStart: () => void
}) {
  const [form, set] = useState<Filters>(() => ({
    ...settings.defaults, sources: readSourceSelection(settings.previous?.sources ?? settings.defaults.sources, settings.sources),
  }))
  const action = useAction()
  const [keywords, setKeywords] = useState((form.keywords ?? [form.keyword]).join("\n"))
  const [locations, setLocations] = useState((form.locations ?? [form.location]).join("\n"))
  const [configurationOpen, setConfigurationOpen] = useState(false)
  const [name, setName] = useState("")
  const [selected, selectPreset] = useState("")
  const [appliedTemplate, setAppliedTemplate] = useState("")
  const presets = useQuery({
    queryKey: ["discovery", "presets"],
    queryFn: () => discover<Preset[]>("/presets"),
    enabled: configurationOpen,
  })
  const states = useQuery({
    queryKey: ["discovery", "sources"],
    queryFn: () => discover<Record<string, SourceStatus>>("/sources"),
    refetchInterval: running && configurationOpen ? 2000 : 15000,
  })
  const client = useQueryClient()
  const switchElements = useRef(new Map<string, HTMLButtonElement>())
  const restoreFocus = useRef<string | null>(null)
  const mode = useMutation({
    mutationFn: async ({ id, enabled, ids }: { id: string; enabled: boolean; ids: string[] }) => {
      await discover("/sources/" + id + "/mode", { mode: enabled ? "active" : "disabled" })
      return saveSourceSelection(ids, settings.sources)
    },
    onSuccess: async sources => {
      set(current => ({ ...current, sources }))
      await client.invalidateQueries({ queryKey: ["discovery"] })
    },
  })
  // The switch can move rows when its selected state changes. Preserve keyboard
  // focus after the persisted transition, without stealing it if focus moved.
  useEffect(() => {
    if (mode.isPending || restoreFocus.current === null) return
    const element = switchElements.current.get(restoreFocus.current)
    restoreFocus.current = null
    if (element && !element.disabled && document.activeElement === document.body)
      element.focus({ preventScroll: true })
  }, [mode.isPending])
  const probe = useMutation({
    mutationFn: () => discover<{ok: boolean; error: string | null}>("/sources/jooble/test", {}),
    onSettled: () => client.invalidateQueries({ queryKey: ["discovery", "sources"] }),
  })
  const tavilyProbe = useMutation({
    mutationFn: () => discover<{ok: boolean; error: string | null}>("/sources/tavily/test", {}),
    onSettled: () => client.invalidateQueries({ queryKey: ["discovery", "sources"] }),
  })
  const [confirmBenchmark, setConfirmBenchmark] = useState(false)
  const indexBenchmark = useMutation({
    mutationFn: (config: Filters) => discover<{ok:boolean; error?:string; credits:number; planned_credits:number;
      methods?:Record<string,{urls:number; passed:number; dated_and_eligible:number; queries:number}>; note?:string}>("/benchmark/index", {config,confirm_credits:true}),
    onSettled: () => client.invalidateQueries({queryKey:["discovery","sources"]}),
    onSuccess: () => setConfirmBenchmark(false),
  })
  const [now, setNow] = useState(Date.now() / 1000)
  useEffect(() => {
    if (!configurationOpen) return
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => window.clearInterval(timer)
  }, [configurationOpen])
  const terms = uniqueQueryLines(keywords)
  const places = uniqueQueryLines(locations)
  const repeats = keywords.split("\n").filter(line => line.trim()).length +
    locations.split("\n").filter(line => line.trim()).length - terms.length - places.length
  // A prepared manual search never dispatches sources that are known to be off or unavailable.
  // Presets are not changed; loading one only prepares this draft.
  function canInclude(id: string) {
    const state = states.data?.[id]
    return state?.mode !== "paused" && state?.mode !== "disabled" &&
      state?.allowed !== false && state?.configured !== false
  }
  const selectedSources = knownSources(form.sources, settings.sources).filter(canInclude)
  const body = { ...form, sources: selectedSources, keyword: terms[0], location: places[0], keywords: terms, locations: places }
  const valid =
    terms.length > 0 &&
    terms.length <= 10 &&
    places.length > 0 &&
    places.length <= 8 &&
    [...terms, ...places].every((s) => s.length <= 150) &&
    selectedSources.length > 0
  function load(config: Filters) {
    setAppliedTemplate("")
    set({ ...config, sources: saveSourceSelection(config.sources.filter(canInclude), settings.sources) })
    setKeywords((config.keywords ?? [config.keyword]).join("\n"))
    setLocations((config.locations ?? [config.location]).join("\n"))
  }
  function applyTemplate(template: SearchTemplate) {
    const next = applySearchTemplate(form, template)
    set(next)
    setKeywords(template.keywords.join("\n"))
    setLocations(template.location)
    selectPreset("")
    setAppliedTemplate(template.title + " · " + template.location)
  }
  function update<K extends keyof Filters>(k: K, v: Filters[K]) {
    set(current => ({ ...current, [k]: v }))
  }
  function toggleSource(id: string, enabled: boolean, keyboard: boolean) {
    if (keyboard) restoreFocus.current = id
    const ids = enabled ? [...selectedSources, id] : selectedSources.filter(source => source !== id)
    mode.mutate({ id, enabled, ids })
  }
  return (
    <Card className="panel search-config-card">
      <SectionHeader title="Search configuration" description={`${terms.length * places.length * selectedSources.length} possible query combinations`} action={
        <div className="toolbar">
          {!configurationOpen && <Button variant="default" disabled={running || action.isPending || mode.isPending || !valid}
            onClick={() => action.mutate({path:"/searches",body},{onSuccess:onStart})}>{action.isPending ? "Starting search…" : "Search now"}</Button>}
          <Button aria-expanded={configurationOpen} aria-controls="discovery-configuration" onClick={() => setConfigurationOpen(!configurationOpen)}>
            <SlidersHorizontal size={16} aria-hidden="true" />{configurationOpen ? "Collapse filters" : "Configure search"}
          </Button>
        </div>
      } />
      {!configurationOpen && <><div className="search-config-summary"><div><small>Keywords</small><strong>{terms.slice(0,3).join(" · ")}{terms.length>3 ? ` +${terms.length-3} more` : ""}</strong></div><div><small>Locations</small><strong>{places.join(" · ")}</strong></div><div><small>Sources</small><strong>{selectedSources.length} selected</strong></div></div>{action.error && <Failure error={action.error} />}</>}
      {configurationOpen && settings.previous && <Button className="previous-search" disabled={mode.isPending} onClick={() => load(settings.previous!)}>Use last search</Button>}
      <form id="discovery-configuration" hidden={!configurationOpen}
        onSubmit={(e) => {
          e.preventDefault()
          if (running || action.isPending || mode.isPending || !valid) return
          action.mutate({ path: "/searches", body }, { onSuccess: onStart })
        }}
      >
        <DiscoverySearchTemplates disabled={mode.isPending || action.isPending} onApply={applyTemplate} applied={appliedTemplate}/>
        <div className="discovery-fields search-query-fields">
          <label>
            Keywords · one per line (up to 10)
            <Textarea rows={3} value={keywords} onChange={(e) => setKeywords(e.target.value)} />
          </label>
          <label>
            Locations · one per line (up to 8)
            <Textarea rows={3} value={locations} onChange={(e) => setLocations(e.target.value)} />
          </label>
        </div><div className="discovery-fields">
          <label>
            Required skill
            <Input
              maxLength={150}
              list="discovery-skills"
              value={form.skill}
              onChange={(e) => update("skill", e.target.value)}
            />
            <datalist id="discovery-skills">
              {settings.skills.map((skill) => (
                <NativeSelectOption key={skill}>{skill}</NativeSelectOption>
              ))}
            </datalist>
          </label>
          <label>
            Contract
            <NativeSelect value={form.kind} onChange={(e) => update("kind", e.target.value)}>
              <NativeSelectOption value="internship">Internship</NativeSelectOption>
              <NativeSelectOption value="pfe">Stage PFE</NativeSelectOption>
              <NativeSelectOption value="apprenticeship">Apprenticeship</NativeSelectOption>
              <NativeSelectOption value="junior_fulltime">Junior full-time</NativeSelectOption>
              <NativeSelectOption value="fulltime">Full-time (all seniorities)</NativeSelectOption>
            </NativeSelect>
          </label>
          <div className="search-field-guide"><label>Maximum age in days (0 for any)
            <Input type="number" min={0} max={365} value={form.days} aria-describedby="search-age-guide" onChange={e => update("days", Number(e.target.value))}/>
          </label>
            <div className="toolbar">
              <Button type="button" size="sm" aria-pressed={form.days === 7} onClick={() => update("days", 7)}>7 days</Button>
              <Button type="button" size="sm" aria-pressed={form.days === 30} onClick={() => update("days", 30)}>30 days</Button>
            </div>
            <small id="search-age-guide">7 days focuses on new postings. 30 days gives broader coverage, but older roles may have closed.</small>
          </div>
          {!["junior_fulltime","fulltime"].includes(form.kind) && <div className="search-field-guide"><label>Duration in months (0 for any)
            <Input type="number" min={0} max={36} value={form.months} aria-describedby="search-duration-guide" onChange={e => update("months", Number(e.target.value))}/>
          </label><small id="search-duration-guide">Exact duration is optional. Use minimum duration instead if longer internships are acceptable.</small></div>}
          <div className="search-field-guide"><label>Match limit per query and source
            <Input type="number" min={1} max={100} value={form.limit} aria-describedby="search-limit-guide" onChange={e => update("limit", Number(e.target.value))}/>
          </label><small id="search-limit-guide">Start with 10–20. Increase only if a focused search misses relevant roles; provider limits still apply.</small></div>
        </div>
        {!["junior_fulltime","fulltime"].includes(form.kind) && <div className="discovery-fields">
          <label>Minimum internship duration (months, 0 for any)
            <Input type="number" min={0} max={36} value={form.minimum_months ?? 0}
              onChange={e => update("minimum_months", Number(e.target.value))} />
          </label>
          <div className="search-field-guide"><label><input type="checkbox" checked={form.allow_unknown_duration ?? false}
            aria-describedby="search-unknown-duration-guide" onChange={e => update("allow_unknown_duration", e.target.checked)} /> Include unknown or conflicting duration for eligibility review
          </label><small id="search-unknown-duration-guide">Off keeps the duration filter strict. On includes uncertain durations for manual review; it does not confirm eligibility.</small></div>
        </div>}
        <label><input type="checkbox" checked={form.allow_unknown_remote ?? false}
          onChange={e => update("allow_unknown_remote", e.target.checked)} /> Include remote roles with unverified worldwide eligibility for review</label>
        <p className="text-muted-foreground text-sm">Provisional listings are saved in Eligibility review, not confirmed matches. Explicitly restricted or too-short listings remain excluded.</p>
        {repeats > 0 && <p className="empty-copy">{repeats} repeated keyword or location {repeats === 1 ? "line is" : "lines are"} counted once.</p>}
        <div className="query-chips">
          <div className="toolbar" aria-label="Selected keywords">{terms.map((term, index) => <Button key={index} type="button" className="chip" onClick={() => setKeywords(terms.filter((_, i) => i !== index).join("\n"))} aria-label={`Remove keyword ${term}`}>{term}<X size={12} aria-hidden="true" /></Button>)}</div>
          <div className="toolbar" aria-label="Selected locations">{places.map((place, index) => <Button key={index} type="button" className="chip" onClick={() => setLocations(places.filter((_, i) => i !== index).join("\n"))} aria-label={`Remove location ${place}`}>{place}<X size={12} aria-hidden="true" /></Button>)}</div>
        </div>
        <details className="source-selector" open><summary>Automatic discovery sources · {selectedSources.length} selected</summary><fieldset className="source-grid">
          <legend className="sr-only">Automatic discovery sources</legend>
          {configurationOpen && orderedSourceEntries(settings.sources, selectedSources).map(([k, name], index) => {
            const state = states.data?.[k]
            const wait = Math.max(0, Math.ceil((state?.available ?? 0) - now))
            return (
              <Fragment key={k}>
              {index === 0 && selectedSources.length > 0 && <div className="source-group-label">Selected sources ({selectedSources.length})</div>}
              {index === selectedSources.length && <div className="source-group-label">Other sources ({Object.keys(settings.sources).length - selectedSources.length})</div>}
              <div className="discovery-source" data-selected={selectedSources.includes(k)}>
                <strong className="source-name">{name}</strong>
                <div className="source-mode">
                  <span>{!state ? "Unknown" : selectedSources.includes(k) ? "Enabled" : "Disabled"}</span>
                  <Switch aria-label={name + " enabled"}
                    ref={element => { if (element) switchElements.current.set(k, element); else switchElements.current.delete(k) }}
                    disabled={!state || mode.isPending || state.allowed === false || state.configured === false}
                    checked={selectedSources.includes(k)}
                    onCheckedChange={(enabled, event) => toggleSource(k, enabled, event.detail === 0)}/>
                </div>
                <div className="source-info">
                  {state?.geography && <small>Coverage · {state.geography}</small>}
                  {state?.access && <Badge tone={state.allowed ? "neutral" : "warning"}>
                    {state.access === "manual_only" ? "Manual / native alerts only" : state.access === "license_required" ?
                      "Authorization required" : state.checked ? "License declared" : "License declared · not tested"}
                  </Badge>}
                  <small className="source-message">
                    {state?.setup ?? state?.error ??
                      (state?.checked ? "Last request succeeded" : state ? "No requests recorded" : "Status unavailable")}
                  </small>
                  {state?.detail && <small>{state.detail}</small>}
                  {(k === "tavily" || k === "jooble") && <small><Link to="/settings#settings-discovery">{state?.configured ? "Manage API key" : "Set up API key"} ↗</Link></small>}
                  {k === "native_alerts" && <small><Link to="/settings#settings-communications">Connect Gmail ↗</Link> · Sync job alerts in Inbox before discovery.</small>}
                  {state?.permission_supported && <small><Link to="/settings#settings-source-permissions">Manage direct source permission ↗</Link></small>}
                  {state?.website && <small><a href={state.website} target="_blank" rel="noreferrer">{k === "tavily" ? "Get a free Tavily API key ↗" : "Open provider / native alerts ↗"}</a>{k !== "tavily" && " · paste a listing in Import a job URL"}</small>}
                  {state?.checked && <small className="flex flex-wrap items-baseline gap-1">Last checked <SearchHistoryTimestamp started={new Date(state.checked * 1000).toISOString()}/></small>}
                  {wait > 0 && <small>Available in {Math.floor(wait / 60)}m {wait % 60}s</small>}
                </div>
                {k === "jooble" && <div className="source-extra">
                  {state?.budget !== undefined && <small>{state.used ?? 0}/{state.budget} requests used · Resets at midnight UTC</small>}
                  <Button type="button" size="sm" disabled={!state?.configured || state.mode === "paused" || state.mode === "disabled" || running || probe.isPending || wait > 0 || (state.used ?? 0) >= (state.budget ?? 0)}
                    onClick={() => probe.mutate()}>{probe.isPending ? "Testing…" : "Test Jooble connection"}</Button>
                  {probe.data && <small role="status">{probe.data.ok ? "Jooble responded. No listings saved by this test." : probe.data.error}</small>}
                  {probe.error && <Failure error={probe.error} />}
                </div>}
                {k === "tavily" && <div className="source-extra">
                  {typeof state?.used === "number" && <small>{state.used}/{state.budget} credits today · Resets at midnight UTC</small>}
                  {typeof state?.monthly_used === "number" && <small>{state.monthly_used}/{state.monthly_budget} credits this UTC month · {state.run_budget} per search</small>}
                  <small>Each focused source-group request costs one credit. A market search uses up to three groups; all share the same free-tier budget.</small>
                  <small>Unknown publication dates are review leads. Filter for uncertain/incomplete jobs to see them.</small>
                  <Button type="button" size="sm" disabled={!state?.configured || state.mode === "paused" || state.mode === "disabled" || running || tavilyProbe.isPending || wait > 0 ||
                    (state.used ?? 0) >= (state.budget ?? 0) || (state.monthly_used ?? 0) >= (state.monthly_budget ?? 0)}
                    onClick={() => tavilyProbe.mutate()}>{tavilyProbe.isPending ? "Testing…" : "Test Tavily connection (1 credit)"}</Button>
                  {tavilyProbe.data && <small role="status">{tavilyProbe.data.ok ? "Tavily responded. No listings saved by this test." : tavilyProbe.data.error}</small>}
                  {tavilyProbe.error && <Failure error={tavilyProbe.error} />}
                  <div className="flex flex-col gap-2 border-t pt-3">
                    <strong>Compare discovery methods</strong>
                    <small>Uses the first two distinct role terms and markets to compare broad and targeted indexed searches. Counts direct links and filter passes; no listings are saved.</small>
                    <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmBenchmark} onChange={e=>setConfirmBenchmark(e.target.checked)}/>Use {2*Math.min(2,terms.length)*Math.min(2,places.length)} free search credits for this benchmark.</label>
                    <Button type="button" size="sm" disabled={!confirmBenchmark || !state?.configured || state.mode!=="active" || running || indexBenchmark.isPending || tavilyProbe.isPending || wait>0 || !terms.length || !places.length}
                      onClick={()=>indexBenchmark.mutate({...body,sources:["tavily"]})}>{indexBenchmark.isPending?"Benchmarking…":"Run equal-credit comparison"}</Button>
                    {indexBenchmark.error && <Failure error={indexBenchmark.error}/>}
                    {indexBenchmark.data && <div role="status" className="text-sm">
                      {indexBenchmark.data.error && <p>{indexBenchmark.data.error}</p>}
                      {indexBenchmark.data.methods && <><p>{indexBenchmark.data.credits}/{indexBenchmark.data.planned_credits} credits used.</p>
                        {Object.entries(indexBenchmark.data.methods).map(([method,result])=><p key={method}><strong>{method==="broad"?"Broad":"Targeted"}:</strong> {result.urls} unique links · {result.passed} passed filters · {result.dated_and_eligible} dated and eligibility supported · {result.queries} queries</p>)}
                        <small>{indexBenchmark.data.note}</small></>}
                    </div>}
                  </div>
                </div>}
                {wait > 0 && selectedSources.includes(k) && <small className="source-extra">{k === "tavily" ? "Skipped during cooldown; retry in a later search" : "Queued until available"}</small>}
              </div>
              </Fragment>
            )
          })}
        </fieldset></details>
        {states.error && <Failure error={states.error} />}
        {mode.error && <Failure error={mode.error} />}
        <p className="empty-copy">Enabled sources are included in this manual search. Turning one off also stops its future scheduled requests; an already dispatched request may finish. Cooling enabled sources queue until available. Source choices are remembered in this browser; saved schedules retain their configurations.</p>
        <p>
          {terms.length * places.length * selectedSources.length} possible query combinations before provider restrictions. Focus on one role and location first; fixed feeds can share requests. Jooble uses Moroccan locations and skips separate city requests when Morocco is selected.
        </p>
        <Button className="primary" disabled={running || action.isPending || mode.isPending || !valid}>
          {action.isPending ? "Starting search…" : "Search now"}
        </Button>
        {action.error && <Failure error={action.error} />}
      </form>
      <div className="saved-searches" hidden={!configurationOpen}><h3>Saved searches</h3>
      <div className="discovery-fields">
        <label>
          Search name
          <Input maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Saved configuration
          <NativeSelect
            value={selected} disabled={mode.isPending}
            onChange={(e) => {
              selectPreset(e.target.value)
              const found = presets.data?.find((p) => String(p.id) === e.target.value)
              if (found) load(found.config)
            }}
          >
            <NativeSelectOption value="">Select a saved search</NativeSelectOption>
            {presets.data?.map((p) => (
              <NativeSelectOption key={p.id} value={p.id}>
                {p.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </label>
      </div>
      <div className="profile-actions">
        <Button
          disabled={!valid || !name.trim() || action.isPending || mode.isPending}
          onClick={() =>
            action.mutate(
              { path: "/presets", body: { name, config: body } },
              { onSuccess: () => setName("") },
            )
          }
        >
          Save configuration
        </Button>
        <Button
          disabled={!selected || action.isPending}
          onClick={() =>
            action.mutate(
              { path: "/presets/" + selected + "/remove", body: {} },
              { onSuccess: () => selectPreset("") },
            )
          }
        >
          Remove saved configuration
        </Button>
      </div>
      {presets.error && <Failure error={presets.error} />}
      </div>
    </Card>
  )
}

function ManualImport({ expanded = false }: { expanded?: boolean }) {
  const client = useQueryClient()
  const [open, setOpen] = useState(expanded)
  const save = useMutation({
    mutationFn: (body: Record<string, FormDataEntryValue>) =>
      discover<{ id: number; created: boolean }>("/jobs/manual", { ...body, published: body.published || null }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["discovery"] }),
  })
  return (
    <Card className="panel">
      <Button aria-expanded={open} onClick={() => setOpen(!open)}>
        Import a job URL
      </Button>
      {open && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const form = e.currentTarget
            save.mutate(Object.fromEntries(new FormData(form)), { onSuccess: () => form.reset() })
          }}
        >
          <p>
            Save a listing from any board locally. JobAgent keeps the link and any details you enter. It
            makes no request to the website.
          </p>
          <div className="discovery-fields">
            <label>
              Job URL
              <Input required name="url" type="url" maxLength={2048} />
            </label>
            <label>
              Position (optional)
              <Input name="title" maxLength={300} />
            </label>
            <label>
              Company (optional)
              <Input name="company" maxLength={200} />
            </label>
            <label>
              Location (optional)
              <Input name="location" maxLength={200} />
            </label>
            <label>Publication date (optional)<Input type="date" name="published" /></label>
            <label>
              Description (paste the listing when available)
              <Textarea name="description" maxLength={20000} />
            </label>
          </div>
          <Button disabled={save.isPending}>Save job link</Button>
          {save.error && <Failure error={save.error} />}
          {save.data && (
            <p role="status">
              {save.data.created ? "Saved" : "Already in discovery"} ·{" "}
              <Link to={"/jobs/" + save.data.id}>View opportunity</Link>
            </p>
          )}
        </form>
      )}
    </Card>
  )
}

function formatRunReport(run: Run) {
  const cfg = run.config
  return [
    `JobAgent discovery run #${run.id} — ${run.started} — ${run.status}`,
    `Queries: ${completedQueries(run)}/${plannedQueries(run)}`,
    `Keywords: ${(cfg.keywords ?? [cfg.keyword || "All keywords"]).join(" · ")}`,
    `Locations: ${(cfg.locations ?? [cfg.location || "All locations"]).join(" · ")}`,
    `Contract: ${cfg.kind}; maximum age: ${cfg.days || "any"} days; exact duration: ${cfg.months || "any"} months; minimum duration: ${cfg.minimum_months ?? 0} months; allow unknown duration: ${cfg.allow_unknown_duration ? "yes" : "no"}; allow unknown worldwide eligibility: ${cfg.allow_unknown_remote ? "yes" : "no"}`,
    `Required skill: ${cfg.skill || "none"}; match limit per query/source: ${cfg.limit}`,
    `Sources: ${cfg.sources.join(", ")}`,
    ...(run.current ? [`Current query: ${run.current}`] : []),
    ...(run.jooble_requests != null ? [`Jooble requests: ${run.jooble_requests}`] : []),
    qualityNote,
    ...cfg.sources.flatMap(source => {
      const { reports, summary, reasons, added, existing, seen, filtered } = sourceReport(run, source)
      return [
        "",
        `${source}: ${summary}`,
        ...(reports.length ? [`Pass rate: ${rate(added+existing, seen)} · Filtered rate: ${rate(filtered, seen)}`] : []),
        ...(reasons.length ? [`Rejections and repeated matches: ${reasons.map(r => r.count + " " + r.label).join(" · ")}`] : []),
        ...reports.map(r => [
          [r.keyword, r.location].filter(Boolean).join(" · "),
          `${r.seen} examined · ${r.added} new · ${r.existing} existing · ${r.filtered} filtered`,
          r.distinct != null ? `${r.distinct} reported distinct` : "",
          r.rejections ? Object.entries(r.rejections).filter(([, count]) => count).map(([reason, count]) => `${count} ${reasonInfo(reason).label}`).join(", ") : "",
          r.error ? `Error: ${r.error}` : "",
          r.deferred ? `Deferred: ${r.deferred}` : "",
          r.deferred_until != null ? `Resumes after ${new Date(r.deferred_until * 1000).toISOString()}` : "",
          r.pages != null ? `${r.pages} provider pages` : "",
          r.index_groups?.length ? `Index groups: ${r.index_groups.join(", ")}` : "",
          r.indexed_hosts ? `Direct leads by site: ${Object.entries(r.indexed_hosts).map(([host,count])=>host+" ("+count+")").join(", ")}` : "",
          r.partial_reason ? `Partial coverage: ${r.partial_reason}` : "",
          r.relevant != null || r.potential != null || r.incomplete != null
            ? `${r.relevant ?? 0} relevant · ${r.potential ?? 0} potential · ${r.incomplete ?? 0} incomplete` : "",
          r.next_offset != null ? `More results queued (offset ${r.next_offset})` : "",
          r.limit_reason ?? "",
        ].filter(Boolean).join(" · ")),
      ]
    }),
  ].join("\n")
}

function CopyHistoryReport({ runs, label }: { runs: Run[]; label: string }) {
  const copy = useMutation({
    mutationFn: async () => {
      await navigator.clipboard.writeText(runs.map(formatRunReport).join("\n\n==========\n\n"))
    },
  })
  return <div className="history-copy">
    <Button size="sm" disabled={!runs.length || copy.isPending} onClick={() => copy.mutate()}>
      <Copy aria-hidden="true" />{label}
    </Button>
    {copy.isSuccess && <span role="status">Copied</span>}
    {copy.isError && <span role="alert">Could not copy. Check your browser clipboard permissions and try again.</span>}
  </div>
}

function OtherSources() {
  return (
    <details className="panel">
      <summary>Native alerts and manual sources</summary>
      <p>Open the provider’s own alerts, then paste the public listing URL and description into Import a job URL. Gmail can display job alerts in Inbox.</p>
      <ul>
        <li><a href="https://www.linkedin.com/help/linkedin/answer/a511279" target="_blank" rel="noreferrer">LinkedIn native alerts</a> · manual import</li>
        <li><a href="https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts" target="_blank" rel="noreferrer">Indeed native alerts</a> · manual import</li>
        <li><a href="https://help.wellfound.com/article/782-saved-searches" target="_blank" rel="noreferrer">Wellfound saved searches and alerts</a> · reviewed direct job listings</li>
        <li>ReKrute, Emploi.ma, Stagiaires.ma, ANAPEC and other employer sites · manual import</li>
      </ul>
      <p>Direct job search requires authorized access. Inbox can save a listing you review when its alert includes a direct link, title, employer and location.</p>
    </details>
  )
}

function plannedQueries(run: Run) {
  return run.planned ?? run.config.sources.length * (run.config.keywords?.length ?? 1) * (run.config.locations?.length ?? 1)
}

function completedQueries(run: Run) {
  return run.reports.filter(report => report.next_offset == null).length
}

function duration(seconds: number) {
  const total = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(total / 3600), minutes = Math.floor(total % 3600 / 60), secs = total % 60
  return hours ? `${hours}h ${minutes}m` : minutes ? `${minutes}m ${secs}s` : `${secs}s`
}

function SearchProgress({ run, sources, action, stale }: {
  run: Run; sources: Settings["sources"]; action: ReturnType<typeof useAction>; stale: boolean
}) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const running = run.status === "running"
  const paused = run.status === "paused"
  const cooldownSource = run.current?.match(/^Queued for (.+) cooldown$/)?.[1]
  const states = useQuery({
    queryKey: ["discovery", "sources"],
    queryFn: () => discover<Record<string, SourceStatus>>("/sources"),
    enabled: !!cooldownSource,
    refetchInterval: cooldownSource ? 2000 : false,
  })
  const total = Math.max(0, plannedQueries(run))
  const complete = Math.min(total, completedQueries(run))
  const percent = total ? Math.floor(complete / total * 100) : 0
  const start = Date.parse(run.started) / 1000
  const elapsed = Number.isFinite(start) ? duration(now - start) : "Unknown"
  const cooldownEnd = cooldownSource ? states.data?.[cooldownSource]?.available : undefined
  const deferred = run.reports.flatMap(r => r.deferred_until != null && r.deferred_until > now ? [r.deferred_until] : [])
  const retryAt = deferred.length ? Math.min(...deferred) : undefined
  const current = run.current?.split(" · ")
  const provider = cooldownSource ?? (current && current.length > 1 ? current[0] : undefined)
  const providerName = provider ? sources[provider] ?? sourceName(provider) : undefined
  const matching = run.current === "Analyzing saved listings locally"
  const title = running ? cooldownSource ? "Waiting for provider" : matching ? "Analyzing matches" : "Discovery in progress" : paused ? "Discovery paused" : "Discovery interrupted"
  const status = running ? cooldownSource ? "Cooldown" : "Running" : paused ? "Paused" : "Interrupted"
  const note = running
    ? cooldownSource ? "The search will continue when a provider is ready." : matching ? "Comparing saved opportunities with your verified profile. No AI usage." : run.current ? "Fetching and evaluating listings. Results are saved as queries finish." : "Preparing the next provider request."
    : paused ? "Completed results are saved. Resume to continue unfinished queries." : "The search stopped before finishing. Saved results are available; resume to continue."
  const counts = run.reports.reduce((sum, r) => ({
    seen: sum.seen + r.seen, added: sum.added + r.added, existing: sum.existing + r.existing, filtered: sum.filtered + r.filtered,
  }), {seen: 0, added: 0, existing: 0, filtered: 0})
  const cancelPath = "/searches/" + run.id + "/cancel"
  const resumePath = "/searches/" + run.id + "/resume"
  return <Card className="panel search-progress" aria-label="Current discovery search">
    <div className="search-progress-heading">
      <span className="search-progress-icon" aria-hidden="true">{running && !cooldownSource ? <LoaderCircle className="discovery-spinner" /> : <Hourglass />}</span>
      <div className="search-progress-copy">
        <div className="search-progress-title"><h2>{title}</h2><Badge tone={running && !cooldownSource ? "info" : "warning"} dot>{status}</Badge></div>
        <p role="status">{note}</p>
      </div>
      <div className="toolbar search-progress-actions">
        {!running && <Button variant="default" disabled={action.isPending} onClick={() => action.mutate({path:resumePath, body:{}})}>
          <Play aria-hidden="true" />{action.isPending && action.variables?.path === resumePath ? "Resuming…" : "Resume search"}</Button>}
        <Button disabled={action.isPending} onClick={() => action.mutate({path:cancelPath, body:{}})}>
          <Square aria-hidden="true" />{action.isPending && action.variables?.path === cancelPath ? "Cancelling…" : "Cancel search"}</Button>
      </div>
    </div>
    {stale && <p role="status" className="empty-copy">Live status refresh failed. Showing the last known progress.</p>}
    <div className="search-progress-track">
      <div><strong>{complete} of {total} queries completed</strong><span>{total ? percent + "%" : "—"}</span></div>
      <progress aria-label="Discovery queries completed" max={total || undefined} value={total ? complete : undefined} />
    </div>
    <div className="search-progress-detail">
      <div><span>Current activity</span><strong>{providerName ?? (running ? matching ? "Local analysis" : "Preparing search" : "Not running")}</strong>
        {!!current && current.length > 1 && !cooldownSource && <small>{current.slice(1).join(" · ")}</small>}
        {!provider && run.current && <small>{run.current}</small>}
        {cooldownSource && <small>{cooldownEnd != null && cooldownEnd > now ? `Provider ready in about ${duration(cooldownEnd - now)}` : "Waiting for provider availability"}</small>}
        {!running && retryAt != null && <small>Earliest known retry in {duration(retryAt - now)}</small>}
      </div>
      <div><span><Clock3 aria-hidden="true" /> Elapsed since start</span><strong>{elapsed}</strong><small>Includes any waiting or pause time</small></div>
      <div><span>Estimated remaining</span><strong>Unknown</strong><small>{running ? "Provider limits and pagination vary." : "Available after resuming and checking provider limits."}</small></div>
    </div>
    <dl className="search-progress-counts">
      {([["Examined", counts.seen], ["New listings", counts.added], ["Already saved", counts.existing], ["Filtered", counts.filtered]] as const).map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{count.toLocaleString()}</dd></div>)}
    </dl>
    <small className="empty-copy">Counts are per query; a listing may be examined more than once. Completed queries include errors and skipped sources.</small>
    {action.error && <Failure error={action.error} />}
  </Card>
}

function eligibilityReasons(job: Listing) {
  const labels: Record<string, string> = {
    unknown_duration: "Internship duration unverified",
    duration_conflict: "Conflicting duration evidence",
    duration_incompatible: "Duration does not meet search criteria",
    unknown_remote: "Worldwide eligibility unverified",
    remote_restricted: "Remote location is restricted",
  }
  return job.eligibility_review?.reasons.map(reason => labels[reason] ?? reason).join(" · ")
}

function ListingStatus({ job }: { job: Listing }) {
  if (job.eligibility_review) return <span title={eligibilityReasons(job)}><Badge tone="warning">Eligibility review</Badge></span>
  return <Badge tone={job.freshness === "unknown" || job.freshness === "stale" || job.availability === "closed" ? "warning" :
    job.state === "shortlisted" ? "success" : "neutral"}>{
      job.availability === "closed" || job.availability === "potentially_stale" ? availabilityLabels[job.availability] :
      job.state === "shortlisted" ? "Saved" : job.state === "dismissed" ? "Dismissed" :
      job.relevance === "uncertain" ? "Needs information" : job.relevance === "irrelevant" ? "Irrelevant" :
      job.relevance === "not_internship" ? "Not an internship" : job.relevance === "transition" ? "Career transition" : job.relevance === "potential" ? "Related technical" : "Direct software"
  }</Badge>
}


function ListingActions({ job, action, disabled }: { job: Listing; action: ReturnType<typeof useAction>; disabled: boolean }) {
  const decide = (state: string) => action.mutate({ path: "/jobs/" + job.id + "/state", body: { state } })
  const shortlisted = job.state === "shortlisted"
  const dismissed = job.state === "dismissed"
  const shortlistLabel = shortlisted ? "Remove from saved" : "Save"
  const dismissLabel = dismissed ? "Restore" : "Dismiss"
  const analyzePath = "/jobs/" + job.id + "/analyze"
  const analyzing = action.isPending && action.variables?.path === analyzePath
  return <div className="listing-actions" role="group" aria-label={`Actions for ${job.title}`}>
    {job.analysis_state === "current" ? <Button asChild className="listing-analyze" variant="default" size="sm">
      <Link to={"/jobs/" + job.id + "#job-overview"}><ScanSearch aria-hidden="true" />View analysis</Link>
    </Button> : <Button className="listing-analyze" variant="default" size="sm" disabled={disabled || action.isPending}
      title="Analyze opportunity" onClick={() => action.mutate({ path: analyzePath, body: {} })}>
      <ScanSearch aria-hidden="true" />{analyzing ? "Analyzing…" : job.analysis_state === "stale" ? "Refresh analysis" : "Analyze"}
    </Button>}
    <div className="listing-secondary-actions">
      <Button type="button" variant="outline" size="icon-sm" title={shortlistLabel} aria-label={shortlistLabel}
        aria-pressed={shortlisted} disabled={action.isPending}
        onClick={() => decide(shortlisted ? "discovered" : "shortlisted")}>
        {shortlisted ? <BookmarkCheck aria-hidden="true" /> : <Bookmark aria-hidden="true" />}
        <span>{shortlistLabel}</span>
      </Button>
      {job.url && <Button asChild variant="outline" size="icon-sm">
        <a href={job.url} target="_blank" rel="noopener noreferrer" title="Open listing" aria-label="Open listing (opens in new tab)">
          <ArrowUpRight aria-hidden="true" /><span>Open listing</span>
        </a>
      </Button>}
      <Button type="button" variant="outline" size="icon-sm" title={dismissLabel} aria-label={dismissLabel}
        className={dismissed ? undefined : "listing-dismiss"} disabled={action.isPending}
        onClick={() => decide(dismissed ? "discovered" : "dismissed")}>
        {dismissed ? <RotateCcw aria-hidden="true" /> : <X aria-hidden="true" />}
        <span>{dismissLabel}</span>
      </Button>
    </div>
  </div>
}

export function Discovery() {
  const [routeParams] = useSearchParams()
  const {hash, key: navigationKey} = useLocation()
  const handledHistoryLink = useRef<string | undefined>(undefined)
  const historyPanel = useRef<HTMLDivElement>(null)
  const importFromAlert = routeParams.get("import") === "alert"
  const settings = useQuery({
    queryKey: ["discovery", "config"],
    queryFn: () => discover<Settings>("/config"),
    retry: false,
  })
  const [page, setPage] = useState(1),
    [historyPage, setHistory] = useState(1)
  const [view, setView] = useState<"table" | "cards">("table")
  const [filters, setFilters] = useState({ q: "", location: "", state: "all", relevance: "useful", source: "", date_status: "all", completeness: "all", analysis_state: "all", min_match: "0", match_scope: "estimate", max_age: "0", hide_duplicates: "false", sort: routeParams.get("sort") === "priority" ? "priority" : "match_score" })
  const latest = useQuery({
    queryKey: ["discovery", "runs", 1],
    queryFn: () => discover<Run[]>("/searches?page=1"),
    enabled: !!settings.data,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 1200 : 30000),
  })
  const older = useQuery({
    queryKey: ["discovery", "runs", historyPage],
    queryFn: () => discover<Run[]>("/searches?page=" + historyPage),
    enabled: !!settings.data && historyPage > 1,
  })
  // A notification links to the newest report, not merely the Discovery route.
  // A distinct navigation key also handles repeated clicks on the same fragment.
  useEffect(() => {
    if (hash !== "#search-history" || handledHistoryLink.current === navigationKey) return
    if (historyPage !== 1) {
      setHistory(1)
      return
    }
    if (!settings.data || latest.isPending || latest.isFetching || !historyPanel.current) return
    const panel = historyPanel.current
    handledHistoryLink.current = navigationKey
    const disclosure = panel.querySelector<HTMLDetailsElement>("details.run-disclosure")
    if (disclosure) disclosure.open = true
    panel.scrollIntoView?.({behavior: "instant", block: "start"})
    panel.focus({preventScroll: true})
  }, [hash, navigationKey, historyPage, latest.isPending, latest.isFetching, settings.data])
  const runs = historyPage === 1 ? latest : older
  const active = latest.data?.find((r) => r.status === "running")
  const unfinished = active ?? (latest.data?.[0] && ["paused", "interrupted"].includes(latest.data[0].status) ? latest.data[0] : undefined)
  const params = new URLSearchParams({ ...filters, page: String(page) })
  const results = useQuery({
    queryKey: [
      "discovery",
      "jobs",
      params.toString(),
      latest.data?.[0]?.id,
      latest.data?.[0]?.status,
      latest.data?.[0]?.reports.reduce((total, report) => total + (report.pages ?? 1), 0),
    ],
    queryFn: () => discover<{ items: Listing[]; total: number }>("/jobs?" + params),
    enabled: !!settings.data,
    refetchInterval: 30000,
  })
  const cache = useQueryClient()
  const [analyzedCount, setAnalyzedCount] = useState(0)
  const batch = useMutation({
    mutationFn: async () => {
      setAnalyzedCount(0)
      let analyzed = 0
      let result: {analyzed: number; remaining: number; no_profile: boolean}
      do {
        result = await discover<typeof result>("/jobs/analyze-pending", {})
        analyzed += result.analyzed
        setAnalyzedCount(analyzed)
      } while (result.remaining > 0 && result.analyzed > 0)
      return { ...result, analyzed }
    },
    onSettled: () => cache.invalidateQueries({ queryKey: ["discovery"] }),
  })
  const cancel = useAction()
  if (settings.error)
    return (
      <Card className="panel">
        <Failure error={settings.error} />
      </Card>
    )
  if (!settings.data) return <Card className="panel"><Skeleton label="Loading discovery" /></Card>
  function filter(k: keyof typeof filters, v: string) {
    setFilters({ ...filters, [k]: v })
    setPage(1)
  }
  return (
    <div className="profile discovery discovery-workspace">
      {importFromAlert && <ManualImport key="alert" expanded />}
      <SearchForm settings={settings.data} running={!!active} onStart={() => setHistory(1)} />

      {unfinished && <SearchProgress run={unfinished} sources={settings.data.sources} action={cancel} stale={latest.isError} />}
      {!unfinished && latest.data?.[0] && <Card className="panel search-progress-result">
        <div role="status"><strong>Last search {latest.data[0].status === "partial" ? "finished with gaps" : latest.data[0].status}</strong>
          <p>{completedQueries(latest.data[0])} of {plannedQueries(latest.data[0])} queries completed · {latest.data[0].reports.reduce((sum, r) => sum + r.added, 0)} new listings saved</p>
        </div>
      </Card>}
      {!latest.data && latest.isPending && <Card className="panel"><Skeleton label="Checking discovery status" /></Card>}
      {!latest.data && latest.isError && <Card className="panel"><Failure error={latest.error} /></Card>}
      <Card className="panel opportunities-panel">
        <SectionHeader title="Discovered internships" description={results.data ? `${results.data.total.toLocaleString()} results` : undefined} action={
          <div className="toolbar segmented" aria-label="Result layout">
            <Button aria-pressed={view === "table"} onClick={() => setView("table")}><List size={16} aria-hidden="true" /> Table</Button>
            <Button aria-pressed={view === "cards"} onClick={() => setView("cards")}><Grid2X2 size={16} aria-hidden="true" /> Cards</Button>
          </div>
        } />
        <div className="toolbar">
          <Button variant="outline" disabled={batch.isPending || cancel.isPending || !!active} onClick={() => batch.mutate()}>
            <ScanSearch aria-hidden="true" />{batch.isPending ? `Analyzing… ${analyzedCount} done` : "Analyze all pending"}
          </Button>
          <small>Manual searches estimate fit locally, including incomplete leads. Analyze all pending includes every page; closed and dismissed listings are skipped.</small>
        </div>
        {batch.error && <Failure error={batch.error} />}
        {batch.isSuccess && <p role="status">{batch.data.no_profile ? "Add verified information in My profile before running bulk analysis." :
          batch.data.remaining ? `Analyzed ${batch.data.analyzed} opportunities. ${batch.data.remaining} still need analysis; try again after the listing or profile changes settle.` :
          batch.data.analyzed ? `Analyzed ${batch.data.analyzed} opportunities.` : "All eligible opportunities are up to date."}</p>}
        <div className="toolbar" aria-label="Eligibility result lane">
          <Button variant={filters.relevance === "useful" ? "default" : "outline"} aria-pressed={filters.relevance === "useful"} onClick={() => filter("relevance", "useful")}>Active opportunities</Button>
          <Button variant={filters.relevance === "eligibility_review" ? "default" : "outline"} aria-pressed={filters.relevance === "eligibility_review"} onClick={() => filter("relevance", "eligibility_review")}>Eligibility review</Button>
        </div>
        {filters.relevance === "eligibility_review" && <p>These listings include provisional fit estimates. Confirm duration or remote eligibility before applying.</p>}
        <div className="discovery-fields results-filters">
          <label>
            Title or company
            <Input value={filters.q} onChange={(e) => filter("q", e.target.value)} />
          </label>
          <label>
            Filter location
            <Input value={filters.location} onChange={(e) => filter("location", e.target.value)} />
          </label>
          <label>
            Sort by
            <NativeSelect value={filters.sort} onChange={(e) => filter("sort", e.target.value)}>
              {["priority", "match_score", "published", "company", "recent"].map((s) => (
                <NativeSelectOption key={s} value={s}>{s === "match_score" ? "Highest match score" : s}</NativeSelectOption>
              ))}
            </NativeSelect>
          </label>
        </div>
        <div className="discovery-fields match-filters">
          <label>Minimum fit score (%)<Input type="number" min={0} max={100} value={filters.min_match}
            onChange={e => filter("min_match", e.target.value || "0")} /></label>
          <label>Score basis<NativeSelect value={filters.match_scope} onChange={event => filter("match_scope", event.target.value)}>
            <NativeSelectOption value="estimate">Fit estimates (include provisional)</NativeSelectOption>
            <NativeSelectOption value="strict">Strict evidence score only</NativeSelectOption>
          </NativeSelect></label>
        </div>
        <details className="advanced-filters"><summary><SlidersHorizontal size={16} aria-hidden="true"/> More filters</summary><div className="discovery-fields">          <label>
            Status
            <NativeSelect value={filters.state} onChange={(e) => filter("state", e.target.value)}>
              {["all", "discovered", "shortlisted", "dismissed"].map((s) => (
                <NativeSelectOption key={s} value={s}>{s === "shortlisted" ? "Saved" : s}</NativeSelectOption>
              ))}
            </NativeSelect>
          </label>
          <label>
            Relevance
            <NativeSelect value={filters.relevance} onChange={(e) => filter("relevance", e.target.value)}>
              <NativeSelectOption value="useful">Active direct and related</NativeSelectOption>
              <NativeSelectOption value="all">All saved opportunities</NativeSelectOption>
              <NativeSelectOption value="relevant">Relevant</NativeSelectOption>
              <NativeSelectOption value="potential">Related technical</NativeSelectOption>
              <NativeSelectOption value="transition">Career transition</NativeSelectOption>
              <NativeSelectOption value="uncertain">Needs more information</NativeSelectOption>
              <NativeSelectOption value="eligibility_review">Eligibility review (provisional)</NativeSelectOption>
              <NativeSelectOption value="irrelevant">Irrelevant</NativeSelectOption>
              <NativeSelectOption value="not_internship">Not an internship</NativeSelectOption>
            </NativeSelect>
          </label>
          <label>Source<NativeSelect value={filters.source} onChange={event => filter("source", event.target.value)}>
            <NativeSelectOption value="">All sources</NativeSelectOption>
            {Object.entries({ ...settings.data?.sources, "linkedin-manual": "LinkedIn · manual",
              "indeed-manual": "Indeed · manual", manual: "Manual import" }).map(([key, name]) => <NativeSelectOption key={key} value={key}>{name}</NativeSelectOption>)}
          </NativeSelect></label>
          <label>Publication<NativeSelect value={filters.date_status} onChange={event => filter("date_status", event.target.value)}>
            <NativeSelectOption value="all">Any publication date</NativeSelectOption><NativeSelectOption value="recent">Fresh</NativeSelectOption>
            <NativeSelectOption value="unknown">Unknown publication date</NativeSelectOption><NativeSelectOption value="stale">Potentially stale</NativeSelectOption>
          </NativeSelect></label>
          <label>Description<NativeSelect value={filters.completeness} onChange={event => filter("completeness", event.target.value)}>
            <NativeSelectOption value="all">Any completeness</NativeSelectOption><NativeSelectOption value="full">Full description</NativeSelectOption>
            <NativeSelectOption value="incomplete">Incomplete or excerpt</NativeSelectOption>
          </NativeSelect></label>
          <label>Maximum publication age (days; 0 for any)<Input type="number" min={0} max={365} value={filters.max_age}
            onChange={e => filter("max_age", e.target.value || "0")} /></label>
          <label><input type="checkbox" checked={filters.hide_duplicates === "true"}
            onChange={e => filter("hide_duplicates", String(e.target.checked))} /> Hide confirmed duplicate discoveries</label>
          <label>Analysis<NativeSelect value={filters.analysis_state} onChange={event => filter("analysis_state", event.target.value)}>
            <NativeSelectOption value="all">Any analysis state</NativeSelectOption><NativeSelectOption value="current">Current</NativeSelectOption>
            <NativeSelectOption value="stale">Needs refresh</NativeSelectOption><NativeSelectOption value="pending">Pending</NativeSelectOption>
          </NativeSelect></label>

        </div>
</details>
        {results.error ? <Failure error={results.error} /> : !results.data ? <Skeleton label="Loading search results" /> :
          !results.data.total ? <EmptyState icon={Compass} title="No internships match these filters" description="Broaden your filters or search another source." /> :
          view === "cards" ? <div className="discovery-results-grid">{results.data.items.map(job => <article className="result-card" key={job.id}>
            <CompanyMark name={job.company} source={job.source} />
            <h3><Link to={"/jobs/" + job.id}>{job.title}</Link></h3>
            <p>{[job.company, job.location].filter(Boolean).join(" · ")}</p>
            <small><DateTime value={job.published} fallback="Date unknown" /> · {sourceName(job.source)}</small>
            <div className="toolbar"><ListingStatus job={job} /><ListingMatch job={job} strict={filters.match_scope === "strict"} /></div>
            <ListingActions job={job} action={cancel} disabled={batch.isPending || !!active} />
          </article>)}</div> : <div className="job-table discovery-table">
            <table>
              <colgroup>{[27, 12, 10, 12, 13, 12, 14].map((width, index) => <col key={index} style={{ width: width + "%" }} />)}</colgroup>
              <thead><tr>{["Opportunity", "Location", "Published", "Source", "Status", "Match", "Actions"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{results.data.items.map(job => <tr key={job.id}>
                <td data-label="Opportunity"><div className="table-opportunity"><CompanyMark name={job.company} source={job.source} /><div>
                  <Link to={"/jobs/" + job.id}>{job.title}</Link><small>{job.company}</small></div></div></td>
                <td data-label="Location">{job.location || "Unspecified"}</td>
                <td data-label="Published"><DateTime value={job.published} fallback="Unknown" /><small>{availabilityLabels[job.availability ?? "unverified"]}</small></td>
                <td data-label="Source">{sourceName(job.source)}{job.last_seen && <small>Seen <DateTime value={job.last_seen} relative /></small>}</td>
                <td data-label="Status"><ListingStatus job={job} /></td>
                <td data-label="Match"><ListingMatch job={job} strict={filters.match_scope === "strict"} /></td>
                <td data-label="Actions"><ListingActions job={job} action={cancel} disabled={batch.isPending || !!active} /></td>
              </tr>)}</tbody>
            </table>
          </div>}
        <div className="profile-actions">
          <Button disabled={page === 1} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <span>
            Page {page} · {results.data?.total ?? 0} results
          </span>
          <Button disabled={page * 15 >= (results.data?.total ?? 0)} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </div>
      </Card>
      <div className="workspace-section-label"><h2>Search management</h2><p>Manage sources, inspect logs and import a specific listing.</p></div>
      <div className="discovery-management"><DiscoveryLogs sources={settings.data.sources}/><div className="management-column"><OtherSources/>{!importFromAlert && <ManualImport/>}</div>
      <Card className="panel search-history-panel" id="search-history" tabIndex={-1} ref={historyPanel}>
        <SectionHeader title="Search history" description="Newest first · local time" action={<CopyHistoryReport key={historyPage} runs={runs.data ?? []} label="Copy history page" />} />
        {active && historyPage > 1 && <Button onClick={() => setHistory(1)}>View active search</Button>}
        {runs.error && <Failure error={runs.error} />}
        {!runs.data?.length && <p>No searches recorded.</p>}
        {runs.data?.map((r, index) => (
          <details key={r.id} className="run-disclosure" open={r.status === "running" ? true : undefined}>
            <summary><DisclosureLabel><span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="flex flex-wrap items-center gap-x-2 gap-y-1"><strong>{r.status}</strong>
                {historyPage === 1 && index === 0 && <Badge tone="info">Latest</Badge>}
                <span className="text-muted-foreground">{(r.config.locations ?? [r.config.location]).join(", ")}</span>
              </span>
              <SearchHistoryTimestamp started={r.started} />
            </span></DisclosureLabel></summary>
            <div className="run-details"><b>
              {(r.config.keywords ?? [r.config.keyword || "All keywords"]).join(", ")} ·{" "}
              {(r.config.locations ?? [r.config.location || "All locations"]).join(", ")}
            </b>
            <p>
              {new Date(r.started).toLocaleString()} · {r.status} · {r.reports.filter(report => report.next_offset == null).length}/
              {plannedQueries(r)} queries{r.current && " · " + r.current}
              {!!r.jooble_requests && ` · ${r.jooble_requests} Jooble requests`}
            </p>
            <CopyHistoryReport runs={[r]} label="Copy report" />
            <SourceQuality run={r} sources={settings.data.sources} />
            {["paused", "interrupted"].includes(r.status) &&
              <Button disabled={cancel.isPending} onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/resume", body: {} })}>
                Resume unfinished queries
              </Button>}

            {["running", "paused", "interrupted"].includes(r.status) && (
              <Button
                disabled={cancel.isPending}
                onClick={() => cancel.mutate({ path: "/searches/" + r.id + "/cancel", body: {} })}
              >
                Cancel search
              </Button>
            )}
            </div></details>
        ))}
        {cancel.error && !unfinished && <Failure error={cancel.error} />}
        <div className="profile-actions">
          <Button disabled={historyPage === 1} onClick={() => setHistory(historyPage - 1)}>
            Newer searches
          </Button>
          <Button disabled={runs.data?.length !== 10} onClick={() => setHistory(historyPage + 1)}>
            Older searches
          </Button>
        </div>
      </Card></div>
    </div>
  )
}
