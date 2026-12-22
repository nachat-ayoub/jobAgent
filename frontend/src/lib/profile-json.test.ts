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

it("keeps simple discovery inputs canonical and does not invent an exact duration", () => {
  const prompt = buildProfilePrompt(sections)
  expect(prompt).toContain('one plain country, city, or remote-scope label per fact')
  expect(prompt).toContain('"Morocco" and "Worldwide remote" are two separate values')
  expect(prompt).toContain("never append them to a destination")
  expect(prompt).toContain('do not substitute generic "Remote"')
  expect(prompt).toContain("A truly unrestricted worldwide listing does not need to name Morocco separately")
  expect(prompt).toContain("Do not infer the applicant's eligibility")
  expect(prompt).toContain("one short role title or confirmed preference per fact")
  expect(prompt).toContain("one name per fact, not a list, sentence")
  expect(prompt).toContain("confirmed start date such as YYYY-MM-DD")
  expect(prompt).toContain('"6 months" (or "6 mois")')
  expect(prompt).toContain('"4–6 months" can inform matching but does not set the exact-duration Discovery filter')
  expect(prompt).toContain('Do not turn a minimum-only condition like "at least 4 months" into an exact 4-month duration')
  expect(prompt).toContain("use Discovery's separate minimum-duration filter instead")
  expect(prompt).toContain("All examples above illustrate syntax only")
})
