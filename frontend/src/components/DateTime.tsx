import { useCallback, useSyncExternalStore } from "react"
import { calendarDay, formatCalendarDate, formatDateTime, parseDateTime, type DateValue } from "@/lib/dates"
import { searchAge } from "./SearchHistoryTimestamp"

const day = 86_400_000
const relativeLimit = 30 * day

/** Schedule updates only at visible label boundaries; stop when hidden or absolute. */
function nextBoundary(instant: number, now: number) {
  const age = now - instant
  if (age < 0) return Math.min(-age, day)
  if (age >= relativeLimit) return null
  const size = [day, 3_600_000, 60_000, 1_000].find(unit => age >= unit) ?? 1_000
  return size - age % size
}

/** Human-readable timestamp with a semantic time element and exact seconds/timezone/ISO on hover. */
export function DateTime({ value, relative = false, timezone, assumeUTC = false, fallback = "Date unavailable" }: {
  value: DateValue; relative?: boolean; timezone?: string; assumeUTC?: boolean; fallback?: string
}) {
  const dateOnly = typeof value === "string" && Number.isFinite(calendarDay(value))
  const instant = dateOnly ? NaN : parseDateTime(value, assumeUTC)
  const absolute = formatDateTime(instant, timezone, false, fallback)
  const snapshot = useCallback(() => {
    const age = Date.now() - instant
    return relative && Number.isFinite(instant) && age >= 0 && age < relativeLimit ? searchAge(instant, Date.now()) : absolute
  }, [relative, instant, absolute])
  const subscribe = useCallback((notify: () => void) => {
    if (!relative || !Number.isFinite(instant)) return () => {}
    let timer: ReturnType<typeof setTimeout> | undefined
    const schedule = () => {
      clearTimeout(timer)
      const wait = nextBoundary(instant, Date.now())
      if (!document.hidden && wait != null) timer = setTimeout(() => {notify(); schedule()}, wait)
    }
    const visibilityChanged = () => {notify(); schedule()}
    schedule()
    document.addEventListener("visibilitychange", visibilityChanged)
    return () => {clearTimeout(timer); document.removeEventListener("visibilitychange", visibilityChanged)}
  }, [relative, instant])
  const display = useSyncExternalStore(subscribe, snapshot)
  if (dateOnly && typeof value === "string") return <time dateTime={value} title={value}>{formatCalendarDate(value, false, fallback)}</time>
  if (!Number.isFinite(instant)) return <>{fallback}</>
  const iso = new Date(instant).toISOString()
  const exact = formatDateTime(instant, timezone, true, fallback)
  return <time dateTime={iso} title={exact + " · " + iso}>{display}</time>
}
