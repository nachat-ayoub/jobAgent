import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"
import { themePresets } from "@/lib/theme-presets"

const channels = (hex: string) => [1, 3, 5].map(i => Number.parseInt(hex.slice(i, i + 2), 16))
const luminance = (hex: string) => channels(hex).map(v => v / 255)
  .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
  .reduce((sum, v, index) => sum + v * [.2126, .7152, .0722][index], 0)
const contrast = (a: string, b: string) => {
  const [lo, hi] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (hi + .05) / (lo + .05)
}
const mix = (a: string, b: string, amount: number) => "#" + channels(a).map((v, i) =>
  Math.round(v * amount + channels(b)[i] * (1 - amount)).toString(16).padStart(2, "0")).join("")
const tokens = (block: string) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[\da-f]{6})(?:;|\s)/gi)].map(m => [m[1], m[2].toLowerCase()]))

describe("Curated TweakCN color presets", () => {
  it("keeps company initials opaque and table row hover translucent", () => {
    const css = readFileSync(resolve(process.cwd(), "src/style.css"), "utf8")
    expect(css).toMatch(/\.icon-tile, \.company-mark\s*\{[^}]*background:\s*var\(--highlight\)/)
    const hoverRules = [...css.matchAll(/\.job-table tbody tr:hover\s*\{([^}]*)\}/g)]
    expect(hoverRules).toHaveLength(1)
    expect(hoverRules[0][1]).toMatch(/background:\s*color-mix\(in srgb,var\(--highlight\) 70%,transparent\)/)
    expect(css).toMatch(/\.job-table \.company-mark\s*\{\s*border-color:var\(--border\)/)
    expect(css).toMatch(/\.company-mark\s*\{[^}]*background: color-mix\(in srgb,var\(--card\) 72%,var\(--foreground\)\)/)
  })
  for (const preset of themePresets) {
    const isDefault = preset.id === "catppuccin"
    const css = readFileSync(resolve(process.cwd(), isDefault ? "src/theme.css" : `src/themes/${preset.id}.css`), "utf8")
    const selectorBase = isDefault ? ":root" : `:root[data-preset="${preset.id}"]`
    for (const [mode, selector] of [["light", selectorBase], ["dark", selectorBase + "[data-theme=dark]"]] as const) {
      it(`${preset.name} ${mode} has readable tokens and exact swatches`, () => {
        expect(css).toContain(selector + " {")
        const required = ["background", "foreground", "card", "card-foreground", "popover", "popover-foreground",
          "primary", "primary-foreground", "secondary", "secondary-foreground", "muted", "muted-foreground",
          "accent", "accent-foreground", "destructive", "destructive-foreground", "border", "input", "ring",
          "chart-1", "chart-2", "chart-3", "chart-4", "chart-5", "sidebar", "sidebar-foreground", "sidebar-primary",
          "sidebar-primary-foreground", "sidebar-accent", "sidebar-accent-foreground", "sidebar-border", "sidebar-ring"]
        const colors = tokens(css.split(selector + " {")[1].split("}")[0])
        for (const key of required) expect(colors[key], key).toMatch(/^#[0-9a-f]{6}$/)
        const keys = ["background", "card", "primary", "foreground"] as const
        for (const key of keys) expect(preset[mode][key]).toBe(colors[key])
        const pairs = [
          ["primary", "primary-foreground"], ["background", "foreground"], ["card", "card-foreground"],
          ["muted", "muted-foreground"], ["background", "muted-foreground"], ["card", "muted-foreground"],
          ["sidebar", "muted-foreground"], ["accent", "accent-foreground"], ["sidebar", "sidebar-foreground"],
          ["popover", "popover-foreground"], ["secondary", "secondary-foreground"],
          ["destructive", "destructive-foreground"], ["sidebar-primary", "sidebar-primary-foreground"],
          ["sidebar-accent", "sidebar-accent-foreground"], ["background", "primary"], ["card", "primary"],
        ]
        for (const [bg, fg] of pairs) {
          expect(colors[bg], bg).toBeDefined()
          expect(colors[fg], fg).toBeDefined()
          expect(contrast(colors[bg], colors[fg]), `${bg}/${fg}`).toBeGreaterThanOrEqual(4.5)
        }
        expect(contrast(mix(colors.primary, colors.foreground, .9), colors["primary-foreground"]), "primary hover").toBeGreaterThanOrEqual(4.5)
        const highlight = mix(colors.primary, colors.card, .11)
        expect(contrast(highlight, colors.primary), "primary highlight").toBeGreaterThanOrEqual(4.5)
        // Standard desktop tables sit on the card; narrow discovery rows
        // have their own background. Check the boundary against both.
        const companyTile = mix(colors.card, colors.foreground, .72)
        expect(contrast(companyTile, colors.foreground), "initials text").toBeGreaterThanOrEqual(4.5)
        for (const surface of [colors.card, colors.background]) {
          const rowHover = mix(highlight, surface, .7)
          expect(rowHover, "hover retains a different fill from the badge").not.toBe(highlight)
          expect(contrast(companyTile, rowHover), "opaque initials tile distinct from hovered row").toBeGreaterThanOrEqual(1.3)
          expect(contrast(colors.foreground, rowHover), "hovered row text").toBeGreaterThanOrEqual(4.5)
        }
        expect(contrast(mix(colors.primary, colors.card, .11), colors["muted-foreground"]), "selected theme description").toBeGreaterThanOrEqual(4.5)
        expect(contrast(mix(colors["muted-foreground"], colors.card, .75), colors.card), "theme control boundary").toBeGreaterThanOrEqual(3)
        expect(contrast(mix(colors.destructive, colors.card, .12), colors.destructive), "destructive alert").toBeGreaterThanOrEqual(4.5)
        expect(contrast(mix(colors["sidebar-primary"], colors.sidebar, .12), colors["sidebar-primary"]), "active sidebar icon").toBeGreaterThanOrEqual(3)
      })
    }
  }
})
