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
  for (const preset of themePresets.filter(item => item.id !== "catppuccin")) {
    const css = readFileSync(resolve(process.cwd(), "src/themes", preset.id + ".css"), "utf8")
    for (const [mode, selector] of [["light", `:root[data-preset="${preset.id}"]`], ["dark", `:root[data-preset="${preset.id}"][data-theme=dark]`]] as const) {
      it(`${preset.name} ${mode} has readable tokens and exact swatches`, () => {
        expect(css).toContain(selector + " {")
        const colors = tokens(css.split(selector + " {")[1].split("}")[0])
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
        expect(contrast(mix(colors.primary, colors.card, .11), colors.primary), "primary highlight").toBeGreaterThanOrEqual(4.5)
        expect(contrast(mix(colors.destructive, colors.card, .12), colors.destructive), "destructive alert").toBeGreaterThanOrEqual(4.5)
        expect(contrast(mix(colors["sidebar-primary"], colors.sidebar, .12), colors["sidebar-primary"]), "active sidebar icon").toBeGreaterThanOrEqual(3)
      })
    }
  }
})
