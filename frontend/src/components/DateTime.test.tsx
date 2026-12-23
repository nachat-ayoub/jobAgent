import { act, cleanup, render, screen } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { DateTime } from "./DateTime"
import { calendarDay, formatCalendarDate, formatDateTime, formatEventTime, formatWallTime, parseDateTime } from "@/lib/dates"

afterEach(() => {cleanup(); vi.restoreAllMocks(); vi.useRealTimers()})

it("preserves literal calendar dates, rejects invalid dates, and distinguishes naive and offset timestamps", () => {
  const date = "2026-12-22"
  expect(calendarDay(date)).toBe(Date.UTC(2026, 11, 22))
  expect(calendarDay("2026-02-30")).toBeNaN()
  expect(parseDateTime("2026-12-22T23:30:00-05:00")).toBe(Date.UTC(2026, 11, 23, 4, 30))
  expect(parseDateTime("2026-12-22T23:30:00")).toBeNaN()
  expect(parseDateTime("2026-12-22T23:30:00", true)).toBe(Date.UTC(2026, 11, 22, 23, 30))
  expect(parseDateTime("2026-02-30T12:00:00Z")).toBeNaN()
  expect(parseDateTime("2026-12-22T24:00:00Z")).toBeNaN()
  expect(formatEventTime("2027-01-10T12:00:00+01:00")).toBe(formatDateTime(Date.UTC(2027, 0, 10, 12), "UTC") + " · UTC+01:00")
  expect(formatDateTime(NaN)).toBe("Date unavailable")
  expect(formatDateTime(0, "not/a-zone")).toBe("Timezone unavailable")
  expect(formatWallTime("2026-12-22T23:30:00")).toBe(formatDateTime(Date.UTC(2026, 11, 22, 23, 30), "UTC") + " · timezone unspecified")
  render(<DateTime value={date} relative timezone="America/Los_Angeles" />)
  expect(screen.getByText(formatCalendarDate(date)).getAttribute("datetime")).toBe(date)
})

it("shows a live recent age with exact time, then uses a full date for an older or future event", () => {
  const instant = Date.UTC(2026, 11, 22, 12)
  vi.useFakeTimers()
  vi.setSystemTime(instant + 119_000)
  vi.spyOn(document, "hidden", "get").mockReturnValue(false)
  const mounted = render(<DateTime value={instant} relative timezone="Africa/Casablanca" />)
  const exact = screen.getByText("1 minute ago")
  expect(exact.getAttribute("datetime")).toBe(new Date(instant).toISOString())
  expect(exact.getAttribute("title")).toContain(new Date(instant).toISOString())
  act(() => vi.advanceTimersByTime(1_000))
  expect(screen.getByText("2 minutes ago")).toBeTruthy()
  mounted.rerender(<DateTime value={instant + 600_000} relative timezone="Africa/Casablanca" />)
  expect(screen.getByText(formatDateTime(instant + 600_000, "Africa/Casablanca"))).toBeTruthy()
  mounted.rerender(<DateTime value={instant - 31 * 86_400_000} relative />)
  expect(screen.getByText(formatDateTime(instant - 31 * 86_400_000))).toBeTruthy()
  mounted.rerender(<DateTime value="invalid" relative fallback="Unknown" />)
  expect(screen.getByText("Unknown")).toBeTruthy()
  mounted.unmount()
  expect(vi.getTimerCount()).toBe(0)
})
