import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, expect, it } from "vitest"
import { SourceQuality } from "./SourceQuality"
import { sourceReport, rate } from "@/lib/source-quality"
import type { Run } from "@/lib/discovery"

afterEach(cleanup)

const run: Run = {
  id:1, started:"2027-01-05T12:00:00Z", status:"partial", current:null, planned:6,
  config: {keyword:"Backend Intern", location:"Morocco", kind:"internship", days:7, months:0, limit:10, skill:"", sources:["jooble","jobicy","alten","nuitee"]},
  reports:[
    {source:"jooble", keyword:"Backend Intern", location:"Morocco", seen:10, added:2, existing:3, filtered:5, distinct:4,
      rejections:{contract:2, unknown_duration:1, stale:1, duplicate:4}, pages:2},
    {source:"jooble", keyword:"React Intern", location:"Morocco", seen:10, added:1, existing:3, filtered:6, distinct:1,
      rejections:{location:3, unknown_date:2, duplicate:4}, next_offset:10, deferred:"Waiting for provider cooldown", deferred_until:1893456000},
    {source:"jobicy", seen:0, added:0, existing:0, filtered:0, error:"Provider unavailable"},
    {source:"jobicy", seen:4, added:1, existing:1, filtered:2, limit_reason:"Source returned its supported result limit"},
    {source:"alten", seen:0, added:0, existing:0, filtered:0, distinct:0, limit_reason:"Source paused by owner"},
  ],
}

it("uses per-query counts and explicit denominators without inventing unique or duplicate counts", () => {
  const jooble=sourceReport(run,"jooble")
  expect(jooble).toMatchObject({seen:20,added:3,existing:6,filtered:11,distinct:5,failed:0,deferred:1,limited:0,unfinished:0})
  expect(rate(jooble.added,jooble.seen)).toBe("15%")
  expect(rate(jooble.added+jooble.existing,jooble.seen)).toBe("45%")
  expect(rate(jooble.filtered,jooble.seen)).toBe("55%")
  expect(jooble.reasons[0]).toMatchObject({key:"duplicate",count:8})
  expect(sourceReport(run,"jobicy")).toMatchObject({distinct:null,failed:1,limited:1,reasons:[{key:"unclassified",count:2}]})
  expect(sourceReport(run,"nuitee").distinct).toBeNull()
  expect(rate(0,0)).toBe("—")
  expect(rate(5,4)).toBe("—")
  expect(rate(1,1000)).toBe("<1%")
})

it("renders compact comparable source summaries and meaningful filtering explanations only on expansion", () => {
  render(<SourceQuality run={run} sources={{jooble:"Jooble Morocco",jobicy:"Jobicy",alten:"ALTEN",nuitee:"Nuitée"}}/>)
  const panel=screen.getByRole("region",{name:"Source quality"})
  expect(within(panel).getByText("20 examined · 15% new yield")).toBeDefined()
  expect(within(panel).getByText("No query statistics recorded")).toBeDefined()
  const jooble=within(panel).getByText("Jooble Morocco").closest("details")!
  expect(jooble.open).toBe(false)
  fireEvent.click(jooble.querySelector("summary")!)
  expect(within(jooble).getByText("45%")).toBeDefined()
  expect(within(jooble).getByText("55%")).toBeDefined()
  expect(within(jooble).getByText(/not an additional rejection count/)).toBeDefined()
  expect(within(jooble).getByText(/location or remote eligibility/)).toBeDefined()
  expect(within(jooble).getByText(/no reliable duration was given/i)).toBeDefined()
  expect(within(jooble).getByText("Waiting for provider cooldown")).toBeDefined()
  const jobicy=within(panel).getByText("Jobicy").closest("details")!
  fireEvent.click(jobicy.querySelector("summary")!)
  expect(within(jobicy).getByText("Provider unavailable")).toBeDefined()
  expect(within(jobicy).getByText(/no reliable distinct count/)).toBeDefined()
  expect(within(jobicy).getByText("Source returned its supported result limit")).toBeDefined()
})
