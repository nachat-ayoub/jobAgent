import { DateTime } from "@/components/DateTime"
import { Badge, DisclosureLabel } from "@/components/ui/workspace"
import { rate, sourceReport, qualityNote, reasonInfo } from "@/lib/source-quality"
import type { Run } from "@/lib/discovery"

function Count({ label, value }: { label:string; value:number|string }) {
  return <div><dt>{label}</dt><dd>{typeof value === "number" ? value.toLocaleString() : value}</dd></div>
}

export function SourceQuality({ run, sources }: {run:Run; sources:Record<string,string>}) {
  return <section className="source-quality" aria-label="Source quality">
    <h3>Source performance</h3>
    <p className="empty-copy">Compare the saved outcomes of each source in this search. Expand a source for filtering reasons, query-level evidence and provider limits.</p>
    <p className="empty-copy">New yield = new listings / examined results. Repeated queries can examine the same listing more than once.</p>
    <details className="quality-count-help"><summary>How these counts work</summary><p>{qualityNote}</p></details>
    {run.config.sources.map(source => {
      const stats = sourceReport(run, source)
      const count = stats.reports.length
      const label = sources[source] ?? source
      return <details key={source} className="quality-source">
        <summary><DisclosureLabel><span className="quality-source-summary">
          <span className="quality-source-title"><strong>{label}</strong>{!count && <Badge>No data</Badge>}
            {stats.failed > 0 && <Badge tone="danger">{stats.failed} query {stats.failed === 1 ? "error" : "errors"}</Badge>}
            {stats.deferred > 0 && <Badge tone="warning">{stats.deferred} deferred</Badge>}
            {stats.limited > 0 && <Badge tone="warning">{stats.limited} limited/skipped</Badge>}</span>
          {!count ? <small>No query statistics recorded</small> : <>
            <span className="quality-source-primary">
              <span><b>{stats.added.toLocaleString()}</b> new</span>
              <span><b>{stats.distinct?.toLocaleString() ?? "—"}</b> reported distinct</span>
              <span><b>{stats.filtered.toLocaleString()}</b> filtered</span>
            </span>
            <small>{stats.seen.toLocaleString()} examined · {rate(stats.added, stats.seen)} new yield</small>
          </>}
        </span></DisclosureLabel></summary>
        {!!count && <div className="quality-source-detail">
          <dl className="quality-metrics">
            <Count label="Passed filters" value={stats.added+stats.existing} />
            <Count label="Pass rate" value={rate(stats.added+stats.existing,stats.seen)} />
            <Count label="Filtered rate" value={rate(stats.filtered,stats.seen)} />
            <Count label="Existing matches" value={stats.existing} />
            <Count label="Recorded queries" value={count} />
            <Count label="Query errors" value={stats.failed} />
            <Count label="Deferred" value={stats.deferred} />
            <Count label="Limited / skipped" value={stats.limited} />
            <Count label="Other unfinished" value={stats.unfinished} />
          </dl>
          <p className="empty-copy">Rates use {stats.seen.toLocaleString()} examined results as the denominator. {stats.distinct == null ? "This report has no reliable distinct count." : ""}</p>
          <h4>Why results were filtered or repeated</h4>
          {stats.reasons.length ? <ul className="quality-reasons">{stats.reasons.map(reason =>
            <li key={reason.key}><span className="quality-reason-count">{reason.count.toLocaleString()}</span><div><strong>{reason.label}</strong><small>{reason.explanation}</small></div></li>
          )}</ul> : <p className="empty-copy">No rejection reasons recorded{stats.filtered ? "; the report contains filtered results without a breakdown." : "."}</p>}
          <h4>Individual queries</h4>
          <ul className="quality-query-list">{stats.reports.map((report, index) => <li key={index}>
            <strong>{[report.keyword, report.location].filter(Boolean).join(" · ") || "Query details unavailable"}</strong>
            <small>{report.seen} examined · {report.added} new · {report.existing} existing · {report.filtered} filtered</small>
            {report.distinct != null && <small>{report.distinct} reported distinct{report.pages != null ? ` · ${report.pages} provider pages` : ""}</small>}
            {(report.relevant != null || report.potential != null || report.incomplete != null) &&
              <small>{[report.relevant != null ? `${report.relevant} relevant` : "", report.potential != null ? `${report.potential} potential` : "", report.incomplete != null ? `${report.incomplete} incomplete` : ""].filter(Boolean).join(" · ")}</small>}
            {!!report.index_groups?.length && <small>Index groups: {report.index_groups.join(" · ")}</small>}
            {!!report.indexed_hosts && <small>Direct leads by site: {Object.entries(report.indexed_hosts).map(([host,count])=>host+" ("+count+")").join(" · ")}</small>}
            {report.partial_reason && <small>Partial coverage: {report.partial_reason}</small>}
            {report.error && <div className="quality-query-issue"><Badge tone="danger">Query error</Badge><p>{report.error}</p></div>}
            {report.deferred && <div className="quality-query-issue"><Badge tone="warning">Deferred</Badge><p>{report.deferred}</p></div>}
            {report.deferred_until != null && <small>Retry after <DateTime value={report.deferred_until*1000} /></small>}
            {report.next_offset != null && <small>More results queued (offset {report.next_offset})</small>}
            {report.limit_reason && <div className="quality-query-issue"><Badge tone="warning">Limit / skipped</Badge><p>{report.limit_reason}</p></div>}
            {!report.error && !report.deferred && !report.limit_reason && report.seen === 0 && <small>No listings examined</small>}
            {!!report.rejections && Object.entries(report.rejections).some(([,value]) => value > 0) &&
              <small>{Object.entries(report.rejections).filter(([,value]) => value > 0).map(([key,value]) => `${value} ${reasonInfo(key).label}`).join(" · ")}</small>}
          </li>)}</ul>
        </div>}
      </details>
    })}
  </section>
}
