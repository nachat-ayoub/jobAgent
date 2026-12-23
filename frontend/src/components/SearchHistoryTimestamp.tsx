import { useCallback, useSyncExternalStore } from "react"

const units = [
  { size: 86_400_000, name: "day" },
  { size: 3_600_000, name: "hour" },
  { size: 60_000, name: "minute" },
  { size: 1_000, name: "second" },
]

/** Display elapsed time using the largest completed unit, not calendar dates. */
export function searchAge(started: number, now: number) {
  if (!Number.isFinite(started)) return "Start time unknown"
  const elapsed = now - started
  if (elapsed < 0) return "Start time is in the future"
  const unit = units.find(item => elapsed >= item.size)
  if (!unit) return "Just now"
  const count = Math.floor(elapsed / unit.size)
  return `${count} ${unit.name}${count === 1 ? "" : "s"} ago`
}

function nextAgeBoundary(started: number, now: number) {
  const elapsed = now - started
  if (elapsed < 0) return Math.min(-elapsed, 86_400_000)
  const size = units.find(item => elapsed >= item.size)?.size ?? 1_000
  return size - elapsed % size
}

/** Only this label updates, and only when its displayed age actually changes. */
export function SearchHistoryTimestamp({ started }: { started: string }) {
  const instant = Date.parse(started)
  const snapshot = useCallback(() => searchAge(instant, Date.now()), [instant])
  const subscribe = useCallback((notify: () => void) => {
    if (!Number.isFinite(instant)) return () => {}
    let timer: ReturnType<typeof setTimeout> | undefined
    const schedule = () => {
      clearTimeout(timer)
      if (!document.hidden) timer = setTimeout(() => {
        notify()
        schedule()
      }, nextAgeBoundary(instant, Date.now()))
    }
    const visibilityChanged = () => {
      notify()
      schedule()
    }
    schedule()
    document.addEventListener("visibilitychange", visibilityChanged)
    return () => {
      clearTimeout(timer)
      document.removeEventListener("visibilitychange", visibilityChanged)
    }
  }, [instant])
  const age = useSyncExternalStore(subscribe, snapshot)
  return <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
    <strong>{age}</strong>
    {Number.isFinite(instant) && <time dateTime={new Date(instant).toISOString()} className="text-muted-foreground text-xs">
      {new Date(instant).toLocaleString()}
    </time>}
  </span>
}
