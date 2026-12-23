import { act, cleanup, render, screen } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { searchAge, SearchHistoryTimestamp } from "./SearchHistoryTimestamp"

const started = "2026-12-23T17:00:00Z"
const start = Date.parse(started)
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers() })

it("formats complete elapsed units, never negative ages or invalid timestamps", () => {
  expect(searchAge(start, start - 1)).toBe("Start time is in the future")
  expect(searchAge(start, start)).toBe("Just now")
  expect(searchAge(start, start + 1_000)).toBe("1 second ago")
  expect(searchAge(start, start + 59_999)).toBe("59 seconds ago")
  expect(searchAge(start, start + 60_000)).toBe("1 minute ago")
  expect(searchAge(start, start + 120_000)).toBe("2 minutes ago")
  expect(searchAge(start, start + 3_600_000)).toBe("1 hour ago")
  expect(searchAge(start, start + 86_400_000)).toBe("1 day ago")
  expect(searchAge(start, start + 172_800_000)).toBe("2 days ago")
  expect(searchAge(NaN, start)).toBe("Start time unknown")
})

it("keeps the exact timestamp while an age refreshes at the next boundary", () => {
  vi.useFakeTimers()
  vi.setSystemTime(start + 59_000)
  vi.spyOn(document, "hidden", "get").mockReturnValue(false)
  const mounted = render(<SearchHistoryTimestamp started={started} />)
  const exact = new Date(started).toLocaleString()
  expect(screen.getByText("59 seconds ago")).toBeTruthy()
  expect(screen.getByText(exact).getAttribute("datetime")).toBe(new Date(started).toISOString())
  act(() => vi.advanceTimersByTime(1_000))
  expect(screen.getByText("1 minute ago")).toBeTruthy()
  act(() => vi.advanceTimersByTime(59_999))
  expect(screen.getByText("1 minute ago")).toBeTruthy()
  act(() => vi.advanceTimersByTime(1))
  expect(screen.getByText("2 minutes ago")).toBeTruthy()
  expect(screen.getByText(exact)).toBeTruthy()
  mounted.unmount()
  expect(vi.getTimerCount()).toBe(0)
})

it("stops updating while hidden and catches up without polling an old timestamp every second", () => {
  vi.useFakeTimers()
  vi.setSystemTime(start + 86_400_000)
  const visibility = vi.spyOn(document, "hidden", "get").mockReturnValue(false)
  render(<SearchHistoryTimestamp started={started} />)
  expect(screen.getByText("1 day ago")).toBeTruthy()
  act(() => {
    visibility.mockReturnValue(true)
    document.dispatchEvent(new Event("visibilitychange"))
  })
  expect(vi.getTimerCount()).toBe(0)
  act(() => vi.setSystemTime(start + 172_800_000))
  expect(screen.getByText("1 day ago")).toBeTruthy()
  act(() => {
    visibility.mockReturnValue(false)
    document.dispatchEvent(new Event("visibilitychange"))
  })
  expect(screen.getByText("2 days ago")).toBeTruthy()
  expect(vi.getTimerCount()).toBe(1)
})
