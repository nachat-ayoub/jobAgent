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

it("asks only about gaps then generates the file directly for local review", () => {
  const prompt = buildProfilePrompt(sections)
  expect(prompt).toContain("reliable facts you already know from our conversations and saved context that I give you permission to use")
  expect(prompt).toContain("Do not ask me to repeat or reconfirm information that is already clear and reliable.")
  expect(prompt).toContain("Ask a short batch of follow-up questions only about genuinely missing, uncertain, outdated or conflicting details.")
  expect(prompt).toContain("or immediately if there are no gaps")
  expect(prompt).toContain("generate a downloadable UTF-8 file named PROFILE.json directly")
  expect(prompt).toContain("without asking me to review or confirm the entire profile again")
  expect(prompt).toContain("JobAgent will provide the final review and approval step")
  expect(prompt).not.toContain("Only after I confirm")
  expect(prompt).not.toContain("show me the facts for confirmation")
  expect(prompt).toContain("do not infer them from nationality or location")
  expect(prompt).toContain("Do not include passwords, tokens, access keys")
  expect(prompt).toContain("If I cannot confirm a value, omit that value rather than using placeholders")
})
