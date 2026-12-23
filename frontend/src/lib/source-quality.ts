import type { Run } from "./discovery"

type Reason = { label: string; explanation: string }
export const rejectionReasons: Record<string, Reason> = {
  non_listing: {label:"non-listing or duplicate search URLs", explanation:"A web search result was a search page, article, repeated URL, or otherwise not an individual job posting."},
  closed_excerpt: {label:"closed listing mention", explanation:"The indexed listing excerpt explicitly indicated that applications were closed."},
  unknown_remote: {label:"worldwide eligibility unavailable", explanation:"The listing did not establish unrestricted worldwide eligibility and the configuration requires confirmation."},
  duration_conflict: {label:"conflicting duration", explanation:"Conflicting internship duration evidence requires review rather than confirmation."},
  restricted_origin: {label:"restricted original sources", explanation:"The original provider could not be accessed under the source's permitted interfaces."},
  insufficient_relevance: {label:"without enough software relevance", explanation:"The listing did not give enough evidence of a software-related role."},
  accepted_limit: {label:"over the accepted-match limit", explanation:"The configured maximum accepted matches had already been reached; more coverage may remain."},
  missing_fields: {label:"missing title, employer or valid link", explanation:"Required listing information or a usable public application URL was missing."},
  contract: {label:"contract mismatch", explanation:"The listing did not match the requested contract or seniority, for example an internship versus a junior full-time role."},
  location: {label:"outside selected geography", explanation:"The stated location or remote eligibility did not match this query's selected market."},
  unknown_location: {label:"location unavailable", explanation:"The provider did not specify enough location information to establish eligibility."},
  stale: {label:"stale listings", explanation:"The publication date was older than the configured age limit."},
  unavailable_details: {label:"listing closed during retrieval", explanation:"Required listing details were unavailable during retrieval."},
  unknown_date: {label:"publication date unavailable", explanation:"The age filter required a valid publication date, but the source did not provide one."},
  duration: {label:"duration mismatch or unavailable", explanation:"The stated internship duration failed the selected exact or minimum duration requirement."},
  unknown_duration: {label:"duration unavailable", explanation:"No reliable duration was given and the configuration requires a known minimum."},
  keyword: {label:"keyword mismatch", explanation:"The listing title and description did not satisfy this query's meaningful search terms."},
  irrelevant_role: {label:"unrelated roles", explanation:"The rules identified a role outside the requested software-related scope."},
  skill: {label:"skill mismatch", explanation:"The listing did not mention the explicitly required skill."},
  duplicate: {label:"already stored or repeated", explanation:"This may be an accepted listing already in the database, or a repeated listing filtered within a query. It is not an additional rejection count."},
  unclassified: {label:"older results without a reason", explanation:"The saved report predates detailed rejection tracking or did not store a breakdown."},
  invalid_expiry: {label:"invalid expiry date", explanation:"The provider supplied expiry information that could not be validated."},
  expired: {label:"expired listings", explanation:"The provider's expiry date indicated the listing was no longer available."},
}

export function reasonInfo(key: string): Reason {
  return rejectionReasons[key] ?? {label:key.replaceAll("_", " "), explanation:"The saved report recorded this provider or filtering reason."}
}

/** Counts refer to local query examinations, not HTTP requests or global distinct jobs. */
export function rate(numerator: number, denominator: number): string {
  if (!Number.isFinite(numerator) || !Number.isFinite(denominator) || denominator <= 0 || numerator < 0 || numerator > denominator) return "—"
  const percent = numerator / denominator * 100
  return percent > 0 && percent < 1 ? "<1%" : Math.round(percent) + "%"
}

export function sourceReport(run: Run, source: string) {
  const reports = run.reports.filter(r => r.source === source)
  const count = (field: "seen" | "added" | "existing" | "filtered") => reports.reduce((total, r) => total + r[field], 0)
  const seen = count("seen"), added = count("added"), existing = count("existing"), filtered = count("filtered")
  // Modern reports store the number first encountered per source. Older runs may lack it.
  const distinct = reports.length > 0 && reports.every(r => r.distinct !== undefined)
    ? reports.reduce((sum, r) => sum + (r.distinct ?? 0), 0) : null
  const failed = reports.filter(r => !!r.error).length
  const deferred = reports.filter(r => !!r.deferred).length
  const limited = reports.filter(r => !!r.limit_reason).length
  const unfinished = reports.filter(r => r.next_offset != null && !r.deferred).length
  const rejectionCounts: Record<string, number> = {}
  for (const report of reports) {
    // Never infer duplicates or unique listings from an old report's existing count.
    for (const [key, value] of Object.entries(report.rejections ?? {unclassified:report.filtered})) {
      if (value > 0) rejectionCounts[key] = (rejectionCounts[key] ?? 0) + value
    }
  }
  const reasons = Object.entries(rejectionCounts)
    .sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([key, value]) => ({key, count:value, ...reasonInfo(key)}))
  const summary = reports.length === 0 ? "No completed queries (no statistics recorded)"
    : [
      distinct == null ? "Distinct count unavailable" : `${distinct} reported distinct listings`,
      `${added} new`, `${existing} existing matches`, `${seen} examined`,
      `${filtered} filtered`, `${rate(added, seen)} new yield`,
      `${failed} query errors`, `${deferred} deferred`, `${limited} limited/skipped`, `${unfinished} unfinished`,
    ].join(" · ")
  return {reports, seen, added, existing, filtered, distinct, failed, deferred, limited, unfinished, reasons, summary}
}

export const qualityNote = "Counts are per query; the same listing may be examined more than once. Distinct counts are reported per source, not globally deduplicated or guaranteed across resumed searches. New yield is new listings divided by examined results. An existing match is not necessarily filtered; duplicate/repeat reasons may overlap existing matches. Query errors count affected queries, not HTTP requests."
