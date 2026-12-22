import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"

const css = readFileSync(resolve(process.cwd(), "src/style.css"), "utf8")
const theme = readFileSync(resolve(process.cwd(), "src/theme.css"), "utf8")
const light = theme.match(/:root\s*\{([^}]+)\}/)?.[1] ?? ""
const dark = theme.match(/:root\[data-theme=dark\]\s*\{([^}]+)\}/)?.[1] ?? ""
const tokens = (block: string) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[\da-f]{6})(?:;|\s)/gi)].map((m) => [m[1], m[2]]))
function luminance(hex: string) {
  const channels = [1,3,5].map(i => Number.parseInt(hex.slice(i,i+2),16)/255)
  return channels.map(channel => channel <= .04045 ? channel/12.92 : ((channel+.055)/1.055)**2.4)
    .reduce((sum, value, index) => sum + value * [.2126,.7152,.0722][index], 0)
}
function contrast(a: string, b: string) {
  const [lo,hi] = [luminance(a), luminance(b)].sort((x,y) => x-y)
  return (hi+.05)/(lo+.05)
}
describe("Catppuccin interaction contrast", () => {
  for (const [name, vars] of [["light", tokens(light)], ["dark", tokens(dark)]] as const) {
    it(`uses readable foregrounds in ${name} mode`, () => {
      const pairs = [
        ["primary","primary-foreground"], ["background","foreground"], ["card","card-foreground"],
        ["muted","muted-foreground"], ["background","muted-foreground"],
        ["accent","accent-foreground"], ["sidebar","sidebar-foreground"],
      ]
      for (const [background, foreground] of pairs) {
        expect(contrast(vars[background], vars[foreground]), `${background}/${foreground}`).toBeGreaterThanOrEqual(4.5)
      }
    })
  }
  it("sets button colors directly for both native and Slot anchor actions", () => {
    expect(css).toMatch(/\[data-slot=button\]\[data-variant=default\]\s*\{[^}]*background:var\(--primary\);[^}]*color:var\(--primary-foreground\)/)
    expect(css).toMatch(/nav a\.active \{[^}]*box-shadow:none/)
  })
})
