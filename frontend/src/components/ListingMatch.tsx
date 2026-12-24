import type { Listing } from "@/lib/discovery"

export function ListingMatch({ job, strict = false }: { job: Listing; strict?: boolean }) {
  const estimate = !strict && job.analysis_state === "current" ? job.fit_estimate : null
  const state = job.analysis_state === "stale" ? "Needs refresh" :
    job.analysis_state === "pending" ? "Pending analysis" :
    estimate == null && job.eligibility_review ? "Eligibility review" :
    estimate == null && job.match_score == null ? (strict && job.fit_estimate != null ? "No strict score" : "Needs posting details") : null
  if (state) return <div className="listing-match listing-match-unscored" title={state}><span aria-hidden="true">—</span><span>{state}</span></div>
  const score = Math.max(0, Math.min(100, (estimate ?? job.match_score)!))
  const provisional = !strict && (job.fit_status === "provisional" || !!job.eligibility_review)
  const label = strict ? "Strict evidence score" : provisional ? "Provisional fit" : "Estimated profile match"
  return <div className="listing-match" title={provisional ? "Provisional estimate from available evidence. Verify the full posting and eligibility." : "Estimated profile match, not an employer or ATS score"}>
    <span className="listing-match-value"><strong>{score}</strong><span>/100</span></span>
    <span className="listing-match-track" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={score}>
      <span style={{width: score + "%"}}/>
    </span>
    {estimate != null && <small className="listing-fit-status">{provisional ? "Provisional" : "Assessed"}{job.fit_confidence != null ? ` · ${job.fit_confidence}% coverage` : ""}</small>}
  </div>
}
