import { expect, it } from "vitest"
import { buildProfilePrompt } from "./profile-json"
import type { Section } from "@/lib/profile"

const sections: Section[] = [
  {key: "skill", label: "Technical skill", group: "Skills", multiple: true, fields: {details: "Context"}},
  {key: "name", label: "Full name", group: "Identity", multiple: false, fields: {}},
  {key: "answer", label: "Screening question", group: "Screening", multiple: true, fields: {answer: "Verified answer"}},
]

it("constructs a generic prompt from actual catalog keys without profile values", () => {
  const prompt = buildProfilePrompt(sections)
  expect(prompt).toContain("ask me to attach it if needed")
  expect(prompt).toContain("Ask a short batch of follow-up questions")
  expect(prompt).toContain("Do not invent facts")
  expect(prompt).toContain("PROFILE.json")
  expect(prompt).toContain('"version": 1')
  expect(prompt).toContain("skill (Technical skill; repeatable): fields: details = Context")
  expect(prompt).toContain("name (Full name; one entry maximum): fields: {}")
  expect(prompt).toContain("answer = Verified answer")
})

