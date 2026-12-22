import { useLayoutEffect, useState } from "react"

/** A small local palette registry. CSS token files are the source of truth. */
export const themePresets = [
  {
    id: "catppuccin", name: "Catppuccin", description: "Soft lavender and calm cool neutrals",
    light: {"background":"#eff1f5","card":"#ffffff","primary":"#8839ef","foreground":"#4c4f69"},
    dark: {"background":"#181825","card":"#1e1e2e","primary":"#cba6f7","foreground":"#cdd6f4"},
  },
  {
    id: "graphite", name: "Graphite", description: "Focused grayscale with a restrained accent",
    light: {"background":"#f0f0f0","card":"#f5f5f5","primary":"#585858","foreground":"#333333"},
    dark: {"background":"#1a1a1a","card":"#202020","primary":"#a0a0a0","foreground":"#d9d9d9"},
  },
  {
    id: "twitter", name: "Twitter", description: "Crisp blue with clean, high-contrast surfaces",
    light: {"background":"#ffffff","card":"#f7f8f8","primary":"#0666a0","foreground":"#0f1419"},
    dark: {"background":"#000000","card":"#17181c","primary":"#1c9cf0","foreground":"#e7e9ea"},
  },
  {
    id: "amethyst-haze", name: "Amethyst Haze", description: "Subtle violet and rose with warm undertones",
    light: {"background":"#f8f7fa","card":"#ffffff","primary":"#6c558d","foreground":"#3d3c4f"},
    dark: {"background":"#1a1823","card":"#232030","primary":"#a995c9","foreground":"#e0ddef"},
  },
] as const

export type ThemePresetId = typeof themePresets[number]["id"]
export type ThemePreset = typeof themePresets[number]
export const defaultThemePreset: ThemePresetId = "catppuccin"
export const themePresetStorageKey = "jobagent-theme-preset"

export function normalizeThemePreset(value: unknown): ThemePresetId {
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
