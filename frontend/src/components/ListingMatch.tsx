import type { Listing } from "@/lib/discovery"

export function ListingMatch({ job }: { job: Listing }) {
  const state = job.eligibility_review ? "Not confirmed" : job.analysis_state === "stale" ? "Needs refresh" :
    job.match_score == null || job.analysis_state === "pending" ? (job.analysis_state === "current" ? "Insufficient evidence" : "Pending analysis") : null
  if (state) return <div className="listing-match listing-match-unscored" title={state}><span aria-hidden="true">—</span><span>{state}</span></div>
  const score = Math.max(0, Math.min(100, job.match_score!))
  return <div className="listing-match" title="Estimated profile match, not an employer or ATS score">
    <span className="listing-match-value"><strong>{score}</strong><span>/100</span></span>
    <span className="listing-match-track" role="meter" aria-label="Estimated profile match" aria-valuemin={0} aria-valuemax={100} aria-valuenow={score}>
      <span style={{width: score + "%"}}/>
    </span>
  </div>
}

