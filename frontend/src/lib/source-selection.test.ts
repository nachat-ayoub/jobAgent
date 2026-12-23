import { afterEach, expect, it, vi } from "vitest"
import { knownSources, orderedSourceEntries, readSourceSelection, saveSourceSelection, sourceSelectionKey } from "./source-selection"

const catalog = { alten: "ALTEN", jooble: "Jooble", jobicy: "Jobicy" }
afterEach(() => { localStorage.clear(); vi.restoreAllMocks() })

it("falls back to valid defaults for absent or malformed browser preferences", () => {
  expect(readSourceSelection(["alten", "gone", "alten"], catalog)).toEqual(["alten"])
  for (const raw of ["not json", "null", '{"sources":["jobicy"]}', '["alten",42]']) {
    localStorage.setItem(sourceSelectionKey, raw)
    expect(readSourceSelection(["jooble"], catalog)).toEqual(["jooble"])
  }
})
it("keeps intentional empty selection, ignores removed IDs and never saves unknown values", () => {
  expect(saveSourceSelection(["jobicy","unknown","jobicy","__proto__"], catalog)).toEqual(["jobicy"])
  expect(localStorage.getItem(sourceSelectionKey)).toBe('["jobicy"]')
  expect(readSourceSelection(["alten"], { alten: "ALTEN" })).toEqual([])
  expect(saveSourceSelection([], catalog)).toEqual([])
  expect(readSourceSelection(["alten"], catalog)).toEqual([])
  expect(knownSources(["constructor"], catalog)).toEqual([])
})
it("keeps stable catalog order in selected and unselected groups", () => {
  expect(orderedSourceEntries(catalog, ["jobicy","alten"]).map(([id]) => id)).toEqual(["alten","jobicy","jooble"])
})
it("keeps manual controls functional if local storage is unavailable", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw Error("blocked") })
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw Error("blocked") })
  expect(readSourceSelection(["alten"], catalog)).toEqual(["alten"])
  expect(saveSourceSelection(["jobicy"], catalog)).toEqual(["jobicy"])
})
