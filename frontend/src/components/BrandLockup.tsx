import { AGENT, JOB, MATCH, MONOGRAM } from "@/assets/brand/geometry"
import "./BrandLockup.css"

/**
 * Decorative, theme-aware brand inside the already-labelled home link.
 * The layout hides brand-copy in the collapsed sidebar and restores it on mobile.
 */
export function BrandLockup() {
  return <span className="brand-lockup" aria-hidden="true">
    <svg className="brand-mark" viewBox="0 0 40 40" width="40" height="40" focusable="false">
      <path d={MONOGRAM} fill="var(--brand-primary)" />
      <path d={MATCH} fill="none" stroke="var(--brand-match)" strokeWidth="4.5"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
    <span className="brand-copy">
      <svg className="brand-wordmark" viewBox="0 0 132 32" width="132" height="32" focusable="false">
        <g transform="translate(2 2)" fill="none" strokeWidth="2.8"
          strokeLinecap="round" strokeLinejoin="round">
          <g stroke="currentColor">{JOB.map(path => <path key={path} d={path}/>)}</g>
          <g stroke="var(--brand-wordmark)">{AGENT.map(path => <path key={path} d={path}/>)}</g>
        </g>
      </svg>
      <small>Career workspace</small>
    </span>
  </span>
}
