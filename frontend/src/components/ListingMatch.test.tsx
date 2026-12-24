import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, expect, it } from "vitest"
import { CompanyMark } from "@/components/ui/workspace"
import { ListingMatch } from "@/components/ListingMatch"
import type { Listing } from "@/lib/discovery"
import { sourceFavicon } from "@/lib/source-favicon"

afterEach(cleanup)
const job = {id:1,title:"Backend",company:"Example Co",source:"scalian",location:"Morocco",
  published:null,url:"https://example.test/job",state:"discovered",freshness:"recent",
  relevance:"relevant",priority:1,skills:[],analysis_state:"current"} satisfies Listing

it("uses only fixed provider domains and no private listing data",()=>{
  expect(sourceFavicon("scalian")).toBe("https://www.google.com/s2/favicons?domain=scalian.com&sz=64")
  expect(sourceFavicon("trigo")).toContain("domain=trigo-group.com")
  expect(sourceFavicon("linkedin-manual")).toContain("domain=linkedin.com")
  expect(sourceFavicon("https://private.example/secret")).toBeUndefined()
  expect(sourceFavicon("__proto__")).toBeUndefined()
  expect(sourceFavicon("manual")).toBeUndefined()
})
it("shows initials before loading and after an icon failure",()=>{
  const {container,rerender}=render(<CompanyMark name="Example Co" source="scalian"/>)
  expect(screen.getByText("EC")).toBeTruthy()
  const img=container.querySelector("img")!
  expect(img.getAttribute("referrerpolicy")).toBe("no-referrer")
  expect(img.getAttribute("loading")).toBe("lazy")
  Object.defineProperty(img,"naturalWidth",{value:64})
  fireEvent.load(img)
  expect(screen.queryByText("EC")).toBeNull()
  expect(container.querySelector(".company-mark")?.getAttribute("data-source-icon")).toBe("true")
  fireEvent.error(img)
  expect(screen.getByText("EC")).toBeTruthy()
  expect(container.querySelector("img")).toBeNull()
  rerender(<CompanyMark name="Another Employer" source="trigo"/>)
  expect(container.querySelector("img")?.src).toContain("trigo-group.com")
  expect(screen.getByText("AE")).toBeTruthy()
})
it("uses the initials for a tiny generic favicon",()=>{
  const {container}=render(<CompanyMark name="Example" source="jooble"/>)
  const img=container.querySelector("img")!
  Object.defineProperty(img,"naturalWidth",{value:16})
  fireEvent.load(img)
  expect(screen.getByText("E")).toBeTruthy()
  expect(container.querySelector("img")).toBeNull()
})
it("shows readable score, without a fake zero for missing or provisional evidence",()=>{
  const {rerender}=render(<ListingMatch job={{...job,match_score:20}}/>)
  expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("20")
  expect(screen.getByText("20")).toBeTruthy()
  rerender(<ListingMatch job={{...job,match_score:null}}/>)
  expect(screen.getByText("Needs posting details")).toBeTruthy()
  expect(screen.queryByRole("meter")).toBeNull()
  rerender(<ListingMatch job={{...job,match_score:85,eligibility_review:{reasons:["eligibility unknown"]}}}/>)
  expect(screen.getByText("Eligibility review")).toBeTruthy()
  expect(screen.queryByRole("meter")).toBeNull()
  rerender(<ListingMatch job={{...job,analysis_state:"stale",match_score:85}}/>)
  expect(screen.getByText("Needs refresh")).toBeTruthy()
  expect(screen.queryByRole("meter")).toBeNull()
})

it("shows provisional compatibility and coverage without claiming verified eligibility",()=>{
  render(<ListingMatch job={{...job,match_score:null,fit_estimate:82,fit_confidence:35,fit_status:"provisional",eligibility_review:{reasons:["unknown duration"]}}}/>)
  expect(screen.getByRole("meter",{name:"Provisional fit"}).getAttribute("aria-valuenow")).toBe("82")
  expect(screen.getByText("Provisional · 35% coverage")).toBeTruthy()
})
