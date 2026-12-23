import { afterEach, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { CVStudio } from "./CVStudio"

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it("saves an edited French letter for the linked internship and opens its saved preview", async () => {
  const requests: unknown[] = []
  const doc = { id: 1, version: 1, kind: "letter", language: "fr", job_id: 9 }
  let saved = false
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (url.endsWith("/discovery/jobs/9")) return Response.json({ id: 9, title: "Stage PFE", company: "Example", location: "Morocco" })
    if (url.includes("/discovery/jobs"))
      return Response.json({ items: [{ id: 9, title: "Stage PFE", company: "Example", location: "Morocco" }] })
    if (options.method === "POST") {
      requests.push(JSON.parse(String(options.body)))
      if (url.endsWith("/draft"))
        return Response.json({
          revision: "draft-test",
          entries: [],
          selected: [],
          draft: "Madame, Monsieur,",
        })
      if (url.endsWith("/delete")) {
        saved = false
        return new Response(null, { status: 204 })
      }
      saved = true
      return Response.json(doc)
    }
    if (url.endsWith("/file")) return new Response("Candidature modifiée")
    return Response.json(saved ? [doc] : [])
  })
  vi.spyOn(window, "confirm").mockReturnValue(true)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/cv-studio?job=9"]}>
        <CVStudio />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  fireEvent.change(screen.getByLabelText("Document"), { target: { value: "letter" } })
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "fr" } })
  await screen.findByText("Selected opportunity")
  fireEvent.click(screen.getByRole("button", { name: "Prepare template draft" }))
  fireEvent.change(await screen.findByLabelText("Edit draft"), {
    target: { value: "Candidature modifiée" },
  })
  fireEvent.click(screen.getByRole("button", { name: "Save draft version" }))
  expect(await screen.findByText("Candidature modifiée", { selector: "pre" })).toBeDefined()
  expect(requests[1]).toMatchObject({
    job_id: 9,
    language: "fr",
    kind: "letter",
    draft: "Candidature modifiée",
  })
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }))
  await waitFor(() => expect(screen.queryByText("Candidature modifiée", { selector: "pre" })).toBeNull())
})

it.each(["codex", "ollama"])("requests one %s selection and waits for review", async (provider) => {
  const posts: string[] = []
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      posts.push(url)
      return Response.json({ revision: "fictional", entries: [], selected: [], draft: null })
    }
    if (url.endsWith("/agent/provider")) return Response.json({ provider })
    if (url.endsWith("/discovery/jobs/9")) return Response.json({ id: 9, title: "Stage PFE", company: "Example", location: "Morocco" })
    return Response.json(url.includes("/discovery/jobs") ? { items: [] } : [])
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/cv-studio?job=9"]}>
        <CVStudio />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  expect(posts).toEqual([])
  await screen.findByText("Selected opportunity")
  fireEvent.click(await screen.findByRole("button", { name: provider === "codex" ? "Tailor CV with Codex" : "Tailor CV with Ollama" }))
  expect(await screen.findByText(/Edit CV content/)).toBeDefined()
  expect(posts).toEqual([`/api/profile/documents/${provider}-draft`])
})

it("copies only the exact saved tailored CV version on explicit click, with a manual fallback", async () => {
  const docs = [
    { id: 7, version: 2, kind: "cv", language: "en", job_id: 9 },
    { id: 6, version: 1, kind: "cv", language: "en", job_id: 9 },
    { id: 5, version: 1, kind: "cv", language: "en", job_id: null },
  ]
  const calls: string[] = []
  const writeText = vi.fn().mockResolvedValue(undefined)
  const originalClipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard")
  const originalCreate = Object.getOwnPropertyDescriptor(URL, "createObjectURL")
  const originalRevoke = Object.getOwnPropertyDescriptor(URL, "revokeObjectURL")
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: {writeText} })
  Object.defineProperty(URL, "createObjectURL", {configurable: true, value: vi.fn(() => "blob:synthetic")})
  Object.defineProperty(URL, "revokeObjectURL", {configurable: true, value: vi.fn()})
  try {
    vi.stubGlobal("fetch", async (url: string) => {
      if (url.endsWith("review-prompt")) {
        calls.push(url)
        return Response.json({prompt: "Review prompt for saved version " + (url.includes("/6/") ? "1" : "2")})
      }
      if (url.endsWith("/file")) return new Response("PDF")
      if (url.includes("/discovery/jobs")) return Response.json({items: []})
      return Response.json(url.endsWith("/documents") ? docs : {})
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter><CVStudio /></MemoryRouter>
      </QueryClientProvider>,
    )
    const previews = await screen.findAllByRole("button", {name: "Preview"})
    fireEvent.click(previews[0])
    const copy = await screen.findByRole("button", {name: "Copy CV review prompt"})
    expect(calls).toEqual([])
    fireEvent.click(copy)
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Review prompt for saved version 2"))
    expect(calls).toEqual(["/api/profile/documents/7/review-prompt"])
    fireEvent.click(previews[1])
    writeText.mockRejectedValueOnce(new Error("denied"))
    fireEvent.click(await screen.findByRole("button", {name: "Copy CV review prompt"}))
    const manual = await screen.findByLabelText("CV review prompt") as HTMLTextAreaElement
    expect(manual.value).toBe("Review prompt for saved version 1")
    expect(calls).toEqual(["/api/profile/documents/7/review-prompt", "/api/profile/documents/6/review-prompt"])
    fireEvent.click(previews[2])
    expect(screen.queryByRole("button", {name: "Copy CV review prompt"})).toBeNull()
  } finally {
    cleanup()
    if (originalClipboard) Object.defineProperty(navigator, "clipboard", originalClipboard)
    else Reflect.deleteProperty(navigator, "clipboard")
    if (originalCreate) Object.defineProperty(URL, "createObjectURL", originalCreate)
    else Reflect.deleteProperty(URL, "createObjectURL")
    if (originalRevoke) Object.defineProperty(URL, "revokeObjectURL", originalRevoke)
    else Reflect.deleteProperty(URL, "revokeObjectURL")
  }
})

it("starts on tailored setup and requires a saved opportunity or explicitly chosen master mode", async () => {
  const calls: unknown[] = []
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      calls.push(JSON.parse(String(options.body)))
      return Response.json({ revision: "test", entries: [], selected: [], draft: null })
    }
    if (url.includes("/discovery/jobs")) return Response.json({items: [
      {id: 9, title: "Backend internship", company: "Example", location: "Morocco"},
    ]})
    if (url.endsWith("/agent/provider")) return Response.json({provider: "template"})
    return Response.json([])
  })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><CVStudio/></MemoryRouter></QueryClientProvider>)
  const prepare = screen.getByRole("button", {name: "Prepare template draft"}) as HTMLButtonElement
  await screen.findByRole("option", {name: "Backend internship · Example · Morocco"})
  expect(prepare.disabled).toBe(true)
  expect(calls).toEqual([])
  fireEvent.change(screen.getByLabelText("Saved opportunity"), {target: {value: "9"}})
  await screen.findByText("Selected opportunity")
  expect(prepare.disabled).toBe(false)
  fireEvent.click(prepare)
  await screen.findByRole("heading", {name: "Review the draft"})
  expect(calls).toEqual([expect.objectContaining({job_id: 9})])
  fireEvent.click(screen.getByRole("button", {name: /Master document/}))
  expect(screen.queryByRole("heading", {name: "Review the draft"})).toBeNull()
  expect(screen.queryByLabelText("Saved opportunity")).toBeNull()
  fireEvent.click(prepare)
  await screen.findByRole("heading", {name: "Review the draft"})
  expect(calls).toEqual([expect.objectContaining({job_id: 9}), expect.objectContaining({job_id: null})])
})
