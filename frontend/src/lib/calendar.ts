import { formatCalendarDate, formatEventTime } from "./dates"
import { profileRequest } from "./profile"

export type Details = {
  company: string; position: string; kind: "interview" | "technical_test"; timezone: string
  start: string; end: string | null; location: string; meeting_url: string; notes: string
  application_id: number | null; message_id: number | null
}
export type Interview = Details & { account?: string; calendar_id?: string; id: number; revision: number; state: string; all_day?: boolean; calendar_change?: string }

export async function calendar<T>(path: string, body?: unknown): Promise<T> {
  const response = await profileRequest("/calendar" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })
  return response.json()
}

export function interviewTime(row: Interview) {
  if (row.all_day) return formatCalendarDate(row.start.slice(0, 10)) + " · All day"
  return formatEventTime(row.start) + " · " + row.timezone
}
