import { expect, it } from "vitest"
import { applySearchTemplate, searchTemplates, uniqueQueryLines } from "./search-templates"
import type { Filters } from "./discovery"

const draft: Filters = { keyword:"Custom", location:"Rabat", kind:"internship", days:7, months:0, minimum_months:5,
  allow_unknown_duration:false, skill:"TypeScript", limit:15, sources:["alten","jobicy"] }

it("offers focused bilingual Morocco, worldwide and distinct junior full-time starting points", () => {
  expect(searchTemplates).toHaveLength(9)
  expect(searchTemplates.filter(template => template.kind === "junior_fulltime").map(template => template.location))
    .toEqual(["Morocco","Worldwide remote"])
  expect(searchTemplates.filter(template => template.kind === "fulltime").map(template => template.location))
    .toEqual(["Morocco","Worldwide remote"])
  for (const template of searchTemplates) {
    expect(template.keywords.length).toBeGreaterThanOrEqual(2)
    expect(template.keywords.length).toBeLessThanOrEqual(4)
    expect(uniqueQueryLines(template.keywords.join("\n"))).toHaveLength(template.keywords.length)
    expect(template.location === "Morocco" || template.location === "Worldwide remote").toBe(true)
  }
})
it("changes scope only on explicit apply and retains stricter duration, source and filter choices", () => {
  const template = searchTemplates.find(template => template.id === "morocco-backend")!
  const applied = applySearchTemplate(draft, template)
  expect(applied).toMatchObject({ keyword: "Stage développeur backend", keywords: ["Stage développeur backend","Backend Developer Intern"],
    location:"Morocco", locations:["Morocco"], kind:"internship", minimum_months:5, days:7, months:0, allow_unknown_duration:false,
    limit:15, skill:"TypeScript", sources:["alten","jobicy"] })
  expect(draft.keyword).toBe("Custom")
  const shorter = applySearchTemplate({...draft, minimum_months:0, months:0, allow_unknown_duration:true}, template)
  expect(shorter.minimum_months).toBe(4)
  expect(shorter.months).toBe(0)
  expect(shorter.allow_unknown_duration).toBe(true)
  const junior = applySearchTemplate(draft, searchTemplates.find(item => item.id === "worldwide-junior")!)
  expect(junior.kind).toBe("junior_fulltime")
  expect(junior.locations).toEqual(["Worldwide remote"])
  expect(junior.minimum_months).toBe(5)
})
it("folds repeated query lines but retains distinct terms and first original spelling", () => {
  expect(uniqueQueryLines(" Stage développeur backend\nSTAGE DEVELOPPEUR  BACKEND\n\nBackend Developer Intern\nBackend Developer Intern "))
    .toEqual(["Stage développeur backend","Backend Developer Intern"])
  expect(uniqueQueryLines("Morocco\n MOROCCO \nWorldwide remote")).toEqual(["Morocco","Worldwide remote"])
  expect(uniqueQueryLines("C\nC++\nC#")).toEqual(["C","C++","C#"])
})
