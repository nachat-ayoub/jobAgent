import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { Link, useLocation } from "react-router-dom"
import "./SectionNavigation.css"

type Section = readonly [id: string, label: string]
type Bounds = {id: string; top: number; bottom: number}

/** The most recently reached section, not simply the largest visible card.
 * Equal-top cards share a row; preserve the intentional choice in that row.
 */
export function activeSection(bounds: readonly Bounds[], line: number, viewportEnd: number,
  atBottom: boolean, preferred?: string): string | undefined {
  const ordered = bounds.filter(rect => rect.bottom > rect.top).sort((a, b) => a.top - b.top)
  if (!ordered.length) return undefined
  if (atBottom) return ordered.filter(rect => rect.bottom > line && rect.top < viewportEnd).at(-1)?.id ?? ordered.at(-1)?.id
  const reached = ordered.filter(rect => rect.top <= line)
  const start = reached.at(-1)?.top ?? ordered[0].top
  const row = ordered.filter(rect => Math.abs(rect.top - start) < 2)
  const visibleRow = row.filter(rect => rect.bottom > line)
  const candidates = visibleRow.length ? visibleRow : row
  return candidates.find(rect => rect.id === preferred)?.id ?? candidates[0]?.id
}

export function SectionNavigation({sections, label, className, title}: {
  sections: readonly Section[]
  label: string
  className: string
  title?: string
}) {
  const {pathname, search, hash} = useLocation()
  const nav = useRef<HTMLElement>(null)
  const preferred = useRef<string | undefined>(undefined)
  const anchored = useRef<{id: string; y: number} | undefined>(undefined)
  const [active, setActive] = useState(() => sections.find(([id]) => "#" + id === hash)?.[0] ?? sections[0]?.[0])

  // The route may be lazy, or the opportunity's details may load after the
  // browser first tries the fragment. Handle its hash when the nav mounts.
  // Native focus + instant movement respects keyboard and motion preferences.
  useLayoutEffect(() => {
    const target = sections.find(([id]) => "#" + id === hash)?.[0]
    preferred.current = target
    anchored.current = undefined
    if (!target) return
    const element = document.getElementById(target)
    if (!element) return
    setActive(target)
    element.scrollIntoView?.({block: "start", behavior: "instant"})
    anchored.current = {id: target, y: window.scrollY}
    element.focus({preventScroll: true})
  }, [hash, sections])

  useEffect(() => {
    let frame = 0
    const elements = sections.map(([id]) => document.getElementById(id)).filter((element): element is HTMLElement => !!element)
    function measure() {
      frame = 0
      const viewportEnd = document.documentElement.clientHeight || window.innerHeight
      // The shared sticky header is 52px. CSS target scroll margins also
      // account for a horizontal sticky nav on small screens and job details.
      const margin = elements[0] ? parseFloat(getComputedStyle(elements[0]).scrollMarginTop) : 0
      const line = (Number.isFinite(margin) ? margin : 68) + 8
      const pageHeight = document.scrollingElement?.scrollHeight ?? document.documentElement.scrollHeight
      const bottom = window.scrollY > 0 && window.scrollY + viewportEnd >= pageHeight - 2
      const bounds = elements.map(element => {
        const rect = element.getBoundingClientRect()
        return {id: element.id, top: rect.top, bottom: rect.bottom}
      })
      // Short sections near the bottom cannot always reach the scroll margin.
      // Keep an explicit jump selected until the user actually scrolls again.
      const anchor = anchored.current
      if (anchor && Math.abs(window.scrollY - anchor.y) <= 2 &&
          bounds.some(rect => rect.id === anchor.id && rect.top < viewportEnd && rect.bottom > line)) {
        setActive(anchor.id)
        return
      }
      anchored.current = undefined
      const next = activeSection(bounds, line, viewportEnd, bottom, preferred.current)
      if (next) setActive(previous => previous === next ? previous : next)
    }
    function schedule() {
      if (!frame) frame = window.requestAnimationFrame(measure)
    }
    window.addEventListener("scroll", schedule, {passive: true})
    window.addEventListener("resize", schedule, {passive: true})
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(schedule)
    elements.forEach(element => observer?.observe(element))
    if (nav.current) observer?.observe(nav.current)
    if (nav.current?.parentElement) observer?.observe(nav.current.parentElement)
    schedule()
    return () => {
      window.removeEventListener("scroll", schedule)
      window.removeEventListener("resize", schedule)
      observer?.disconnect()
      if (frame) window.cancelAnimationFrame(frame)
    }
  }, [sections])

  useEffect(() => {
    // Reveal the active chip in horizontal navigation without scrolling the
    // document, changing the hash, or stealing keyboard focus.
    const container = nav.current
    const link = container?.querySelector<HTMLElement>('[aria-current="location"]')
    if (!container || !link || container.scrollWidth <= container.clientWidth) return
    const parent = container.getBoundingClientRect()
    const rect = link.getBoundingClientRect()
    if (rect.left < parent.left) container.scrollLeft += rect.left - parent.left - 8
    else if (rect.right > parent.right) container.scrollLeft += rect.right - parent.right + 8
  }, [active])

  return <nav ref={nav} className={className + " section-navigation"} aria-label={label}>
    {title && <h2>{title}</h2>}
    {sections.map(([id, text]) => <Link key={id} to={{pathname, search, hash: "#" + id}}
      aria-current={active === id ? "location" : undefined}
      onClick={event => {
        if (hash !== "#" + id || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
        event.preventDefault()
        preferred.current = id
        setActive(id)
        const element = document.getElementById(id)
        element?.scrollIntoView?.({block: "start", behavior: "instant"})
        anchored.current = {id, y: window.scrollY}
        element?.focus({preventScroll: true})
      }}>{text}</Link>)}
  </nav>
}
