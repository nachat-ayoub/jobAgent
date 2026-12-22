import { useLayoutEffect, useState } from "react"

/** A small local palette registry. CSS token files are the source of truth. */
export const themePresets = [
  {
    id: "catppuccin", name: "Catppuccin", description: "Soft lavender and calm cool neutrals",
    light: {"background":"#eff1f5","card":"#ffffff","primary":"#8839ef","foreground":"#4c4f69"},
    dark: {"background":"#181825","card":"#1e1e2e","primary":"#cba6f7","foreground":"#cdd6f4"},
  },
  {
    id: "elegant-luxury", name: "Elegant Luxury", description: "Crimson and warm gold on charcoal",
    light: {"background":"#faf7f5","card":"#faf7f5","primary":"#9b2c2c","foreground":"#1a1a1a"},
    dark: {"background":"#1c1917","card":"#292524","primary":"#f87171","foreground":"#f5f5f4"},
  },
  {
    id: "twitter", name: "Twitter", description: "Crisp blue with clean, high-contrast surfaces",
    light: {"background":"#ffffff","card":"#f7f8f8","primary":"#0666a0","foreground":"#0f1419"},
    dark: {"background":"#000000","card":"#17181c","primary":"#1c9cf0","foreground":"#e7e9ea"},
  },
  {
    id: "supabase", name: "Supabase", description: "Emerald green and clean neutral surfaces",
    light: {"background":"#fcfcfc","card":"#fcfcfc","primary":"#006239","foreground":"#171717"},
    dark: {"background":"#121212","card":"#171717","primary":"#4ade80","foreground":"#e2e8f0"},
  },
  {
    id: "amber-minimal", name: "Amber Minimal", description: "Golden amber on minimal neutrals",
    light: {"background":"#ffffff","card":"#ffffff","primary":"#875a00","foreground":"#262626"},
    dark: {"background":"#171717","card":"#262626","primary":"#fbbf24","foreground":"#e5e5e5"},
  },
  {
    id: "solar-dusk", name: "Solar Dusk", description: "Warm orange on earthy neutral surfaces",
    light: {"background":"#fdfbf7","card":"#f8f4ee","primary":"#a34205","foreground":"#4a3b33"},
    dark: {"background":"#1c1917","card":"#292524","primary":"#fb923c","foreground":"#f5f5f4"},
  },
] as const

export type ThemePresetId = typeof themePresets[number]["id"]
export type ThemePreset = typeof themePresets[number]
export const defaultThemePreset: ThemePresetId = "catppuccin"
export const themePresetStorageKey = "jobagent-theme-preset"

export function normalizeThemePreset(value: unknown): ThemePresetId {
  // Migrate the retired preset, preserving the separate light/dark preference.
  if (value === "graphite") return "elegant-luxury"
  if (value === "amethyst-haze") return "supabase"
  if (value === "tangerine") return "solar-dusk"
  return themePresets.find(preset => preset.id === value)?.id ?? defaultThemePreset
}

export function readThemePreset(): ThemePresetId {
  try {
    return normalizeThemePreset(localStorage.getItem(themePresetStorageKey))
  } catch {
    return defaultThemePreset
  }
}

/** Preset is orthogonal to the existing light/dark preference. */
export function useThemePreset() {
  const [preset, setPreset] = useState(readThemePreset)
  useLayoutEffect(() => {
    document.documentElement.dataset.preset = preset
    try {
      localStorage.setItem(themePresetStorageKey, preset)
    } catch {
      // Appearance still works if browser storage is disabled.
    }
  }, [preset])
  return [preset, setPreset] as const
}
