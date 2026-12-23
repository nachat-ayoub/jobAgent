/** Calendar dates are not instants. Preserve the literal day in every browser timezone. */
export function calendarDay(value: string): number {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN
  const instant = Date.parse(value + "T00:00:00Z")
  if (!Number.isFinite(instant) || new Date(instant).toISOString().slice(0, 10) !== value) return NaN
  return instant
}

export type DateValue = string | number | null | undefined

/** Numeric timestamps are milliseconds. Naive timestamps are accepted only when their UTC contract is explicit. */
export function parseDateTime(value: DateValue, assumeUTC = false): number {
  if (typeof value === "number") return Number.isFinite(new Date(value).getTime()) ? value : NaN
  if (typeof value !== "string") return NaN
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$/i.exec(value)
  if (!match || !Number.isFinite(calendarDay(match[1])) || Number(match[2]) > 23 || Number(match[3]) > 59 || Number(match[4] ?? 0) > 59) return NaN
  if (!match[5] && !assumeUTC) return NaN
  return Date.parse(value.replace(" ", "T") + (match[5] ? "" : "Z"))
}

export function formatCalendarDate(value: string | null | undefined, weekday = false, fallback = "Date unavailable") {
  const instant = value ? calendarDay(value) : NaN
  return Number.isFinite(instant) ? new Intl.DateTimeFormat(undefined, {
    timeZone:"UTC", ...(weekday ? {weekday:"short"} : {dateStyle:"medium"}),
  }).format(instant) : fallback
}

export function formatDateTime(instant: number, timezone?: string, detailed = false, fallback = "Date unavailable") {
  if (!Number.isFinite(new Date(instant).getTime())) return fallback
  try {
    return new Intl.DateTimeFormat(undefined, {
      timeZone:timezone, dateStyle:detailed ? "full" : "medium", timeStyle:detailed ? "long" : "short",
    }).format(instant)
  } catch {
    // Never silently replace a requested event timezone with the browser timezone.
    return "Timezone unavailable"
  }
}

/** Display a source's wall-clock timestamp without claiming a timezone or instant. */
export function formatWallTime(value: string) {
  const instant = parseDateTime(value, true)
  return Number.isFinite(instant) ? formatDateTime(instant, "UTC") + " · timezone unspecified" : "Date unavailable"
}

/** Calendar API normalizes the timestamp to its event timezone on the backend.
 * Keep that confirmed wall time and offset rather than depending on browser tzdata. */
export function formatEventTime(value: string) {
  if (!Number.isFinite(parseDateTime(value))) return "Date unavailable"
  const offset = /(Z|[+-]\d{2}:\d{2})$/i.exec(value)?.[1]
  const wall = value.replace(/(Z|[+-]\d{2}:\d{2})$/i, "")
  const display = formatDateTime(parseDateTime(wall, true), "UTC")
  return display + (offset ? " · UTC" + (offset.toUpperCase() === "Z" ? "+00:00" : offset) : "")
}
