import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { useState } from "react"
import { JsonProfileImport } from "./JsonProfileImport"
import type { Section } from "@/lib/profile"

const sections: Section[] = [
  {key: "skill", label: "Technical skill", group: "Skills", multiple: true, fields: {details: "Context"}},
  {key: "name", label: "Full name", group: "Identity", multiple: false, fields: {}},
  {key: "answer", label: "Screening question", group: "Screening", multiple: true, fields: {answer: "Verified answer"}},
  {key: "framework", label: "Framework", group: "Skills & languages", multiple: true, fields: {details: "Context"}},
  {key: "programming", label: "Programming language", group: "Skills & languages", multiple: true, fields: {details: "Context"}},
  {key: "destination", label: "Preferred location", group: "Internship", multiple: true, fields: {}},
]

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

it("copies the visible prompt without calling any network endpoint", async () => {
  const copied = vi.fn().mockResolvedValue(undefined)
  const original = Object.getOwnPropertyDescriptor(navigator, "clipboard")
  Object.defineProperty(navigator, "clipboard", {configurable: true, value: {writeText: copied}})
  const perform = vi.fn()
  try {
    render(<JsonProfileImport busy={false} revision={0} sections={sections} perform={perform}/>)
    fireEvent.click(screen.getByRole("button", {name: "Copy ChatGPT prompt"}))
    await waitFor(() => expect(copied).toHaveBeenCalledWith(
      (screen.getByLabelText("ChatGPT profile prompt") as HTMLTextAreaElement).value
    ))
    expect(await screen.findByText(/Prompt copied/)).toBeTruthy()
    expect(perform).not.toHaveBeenCalled()
  } finally {
    if (original) Object.defineProperty(navigator, "clipboard", original)
    else Reflect.deleteProperty(navigator, "clipboard")
  }
})

it("uploads first, previews matched pending facts, and confirms only ready IDs from the file", async () => {
  const posts: {path: string; body: unknown}[] = []
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if (url.endsWith("/imports/json")) {
      posts.push({path: url, body: opts.body})
      expect(opts.headers).toHaveProperty("Content-Type", "application/json")
      return Response.json({revision: 8, duplicates: 1, matched_pending: [23], proposals: [
        {id: 23, section: "skill", value: "Python", fields: {}, source: "prior.pdf", status: "ready"},
        {id: 41, section: "skill", value: "Git", fields: {}, source: "PROFILE.json", status: "ready"},
        {id: 42, section: "name", value: "Conflicting Name", fields: {}, source: "PROFILE.json", status: "conflict"},
      ]}, {status: 201})
    }
    posts.push({path: url, body: JSON.parse(String(opts.body))})
    return new Response(null, {status: 204})
  })
  function Wrapper() {
    const [revision, setRevision] = useState(7)
    const [notice, setNotice] = useState("")
    return <><JsonProfileImport busy={false} revision={revision} sections={sections}
      perform={async (work) => {setNotice(await work() ?? ""); setRevision(prev => prev + 1)}}/>
      <p>{notice}</p></>
  }
  render(<Wrapper/>)
  const file = new File(['{"version":1,"facts":[]}'], "PROFILE.json", {type: "application/json"})
  fireEvent.change(screen.getByLabelText("Choose JSON profile file"), {target: {files: [file]}})
  expect(await screen.findByText("2 ready")).toBeTruthy()
  expect(screen.getByText("1 existing pending matches")).toBeTruthy()
  expect(screen.getByText("Existing pending match")).toBeTruthy()
  expect(screen.getByText("Conflicting Name")).toBeTruthy()
  expect(posts).toEqual([{path: "/api/profile/imports/json", body: file}])
  fireEvent.click(screen.getByRole("button", {name: "Confirm and save all 2 ready facts"}))
  expect(await screen.findByText("2 facts verified. 1 still need review in the queue.")).toBeTruthy()
  expect(posts[1]).toEqual({path: "/api/profile/proposals/approve", body: {revision: 8, ids: [23, 41]}})
})

it("does not approve a stale import preview", async () => {
  vi.stubGlobal("fetch", async () => Response.json({revision: 4, duplicates: 0, matched_pending: [], proposals: [
    {id: 1, section: "skill", value: "Git", fields: {}, source: "PROFILE.json", status: "ready"},
  ]}, {status: 201}))
  render(<JsonProfileImport busy={false} revision={5} sections={sections} perform={async work => { await work() }}/>)
  fireEvent.change(screen.getByLabelText("Choose JSON profile file"), {target: {files: [new File(["{}"], "PROFILE.json")]}})
  const button = await screen.findByRole("button", {name: "Confirm and save 1 ready fact"}) as HTMLButtonElement
  fireEvent.click(screen.getByRole("button", {name: "Needs review (0)"}))
  expect(screen.getByText("No imported facts in this view.")).toBeTruthy()
  expect(button.disabled).toBe(true)
  expect(screen.getByRole("alert").textContent).toContain("profile changed")
})

it("filters by catalog section and needs-review status but confirms all ready facts in the import", async () => {
  const posts: unknown[] = []
  const facts = [
    {id: 1, section: "skill", value: "SQL", fields: {}, status: "ready"},
    {id: 2, section: "framework", value: "FastAPI", fields: {}, status: "ready"},
    {id: 3, section: "programming", value: "Python", fields: {}, status: "ready"},
    {id: 4, section: "destination", value: "Example location", fields: {}, status: "conflict"},
    {id: 5, section: "framework", value: "React", fields: {}, status: "ready"},
  ]
  vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
    if(url.endsWith("/imports/json")) return Response.json({
      revision: 8, duplicates: 0, matched_pending: [],
      proposals: facts.map(fact => ({...fact, source: "PROFILE.json"})),
    }, {status: 201})
    posts.push(JSON.parse(String(opts.body)))
    return new Response(null, {status: 204})
  })
  function Wrapper() {
    const [revision, setRevision] = useState(7)
    return <JsonProfileImport busy={false} revision={revision} sections={sections}
      perform={async (work) => {await work(); setRevision(prev => prev + 1)}}/>
  }
  render(<Wrapper/>)
  fireEvent.change(screen.getByLabelText("Choose JSON profile file"), {
    target: {files: [new File(["{}"], "PROFILE.json")]},
  })
  expect(await screen.findByText("Showing 5 of 5 imported facts")).toBeTruthy()
  const all = screen.getByRole("button", {name: "All (5)"})
  const review = screen.getByRole("button", {name: "Needs review (1)"})
  expect(all.getAttribute("aria-pressed")).toBe("true")
  expect(screen.getByRole("option", {name: "Technical skill (1)"})).toBeTruthy()
  expect(screen.getByRole("option", {name: "Framework (2)"})).toBeTruthy()
  expect(screen.getByRole("option", {name: "Programming language (1)"})).toBeTruthy()
  expect(screen.getByRole("option", {name: "Preferred location (1)"})).toBeTruthy()
  expect(screen.queryByRole("option", {name: "Screening question (0)"})).toBeNull()

  fireEvent.change(screen.getByLabelText("Profile category"), {target: {value: "framework"}})
  expect(screen.getByText("Showing 2 of 5 imported facts")).toBeTruthy()
  expect(screen.getByText("FastAPI")).toBeTruthy()
  expect(screen.getByText("React")).toBeTruthy()
  expect(screen.queryByText("SQL")).toBeNull()
  expect(screen.queryByText("Python")).toBeNull()
  expect(all.getAttribute("aria-pressed")).toBe("false")
  expect(review.getAttribute("aria-pressed")).toBe("false")

  fireEvent.click(review)
  expect(review.getAttribute("aria-pressed")).toBe("true")
  expect(screen.getByText("Showing 1 of 5 imported facts")).toBeTruthy()
  expect(screen.getByText("Example location")).toBeTruthy()
  expect(screen.queryByText("FastAPI")).toBeNull()
  expect(screen.getByText("4 ready")).toBeTruthy()
  expect(screen.getByText("1 need review")).toBeTruthy()
  expect(posts).toHaveLength(0)

  fireEvent.click(all)
  expect(all.getAttribute("aria-pressed")).toBe("true")
  expect(screen.getByText("SQL")).toBeTruthy()
  fireEvent.change(screen.getByLabelText("Profile category"), {target: {value: "destination"}})
  fireEvent.click(screen.getByRole("button", {name: "Confirm and save all 4 ready facts"}))
  await waitFor(() => expect(posts).toEqual([{revision: 8, ids: [1, 2, 3, 5]}]))
  await waitFor(() => expect(screen.queryByRole("region", {name:"Imported facts"})).toBeNull())
})
