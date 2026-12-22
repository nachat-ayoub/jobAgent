import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, expect, it } from "vitest"
import { useState } from "react"
import { AppearanceSettings } from "./AppearanceSettings"
import { defaultThemePreset, normalizeThemePreset, themePresetStorageKey, useThemePreset } from "@/lib/theme-presets"

function Harness() {
  const [preset, setPreset] = useThemePreset()
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark")
  return <AppearanceSettings preset={preset} onPresetChange={setPreset} dark={dark} onDarkChange={setDark}/>
}

afterEach(() => {
  cleanup()
  localStorage.clear()
  delete document.documentElement.dataset.preset
})

it("uses Catppuccin by default and changes/persists a preset independently of mode", () => {
  localStorage.setItem("theme", "dark")
  const mounted = render(<Harness/>)
  expect(screen.getByRole("radio", { name: "Catppuccin" })).toHaveProperty("checked", true)
  expect(screen.getByRole("radio", { name: "Dark" })).toHaveProperty("checked", true)
  fireEvent.click(screen.getByRole("radio", { name: "Elegant Luxury" }))
  expect(document.documentElement.dataset.preset).toBe("elegant-luxury")
  expect(localStorage.getItem(themePresetStorageKey)).toBe("elegant-luxury")
  expect(localStorage.getItem("theme")).toBe("dark")
  mounted.unmount()
  render(<Harness/>)
  expect(screen.getByRole("radio", { name: "Elegant Luxury" })).toHaveProperty("checked", true)
  expect(screen.getByRole("radio", { name: "Dark" })).toHaveProperty("checked", true)
  fireEvent.click(screen.getByRole("radio", { name: "Light" }))
  expect(document.documentElement.dataset.preset).toBe("elegant-luxury")
  fireEvent.click(screen.getByRole("radio", { name: "Catppuccin" }))
  expect(document.documentElement.dataset.preset).toBe(defaultThemePreset)
})

it("falls back to Catppuccin rather than using unknown CSS selectors", () => {
  localStorage.setItem(themePresetStorageKey, "invalid;data-theme=dark")
  render(<Harness/>)
  expect(screen.getByRole("radio", { name: "Catppuccin" })).toHaveProperty("checked", true)
  expect(document.documentElement.dataset.preset).toBe("catppuccin")
  expect(normalizeThemePreset(null)).toBe("catppuccin")
})

it.each([
  ["graphite", "elegant-luxury", "Elegant Luxury"],
  ["amethyst-haze", "supabase", "Supabase"],
  ["tangerine", "solar-dusk", "Solar Dusk"],
])("migrates retired %s palette without changing mode", (oldId, newId, name) => {
  localStorage.setItem(themePresetStorageKey, oldId)
  localStorage.setItem("theme", "dark")
  render(<Harness/>)
  expect(screen.getByRole("radio", { name })).toHaveProperty("checked", true)
  expect(screen.getByRole("radio", { name: "Dark" })).toHaveProperty("checked", true)
  expect(localStorage.getItem(themePresetStorageKey)).toBe(newId)
  expect(document.documentElement.dataset.preset).toBe(newId)
  expect(localStorage.getItem("theme")).toBe("dark")
})
