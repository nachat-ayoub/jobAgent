import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { expect, it } from "vitest"

it("dims every profile modal consistently without deriving the scrim from theme text colors", () => {
  const css = readFileSync(resolve(process.cwd(), "src/style.css"), "utf8")
  const rule = css.match(/\.profile-dialog::backdrop\s*\{([^}]+)\}/)?.[1]
  expect(rule).toContain("background:rgb(0 0 0 / 58%)")
  expect(rule).toContain("backdrop-filter:blur(2px)")
  expect(rule).not.toContain("--foreground")
})
