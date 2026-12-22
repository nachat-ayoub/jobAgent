import { Check, Moon, Palette, Sun } from "lucide-react"
import { useId } from "react"
import { Card } from "@/components/ui/card"
import { defaultThemePreset, themePresets, type ThemePresetId } from "@/lib/theme-presets"
import "./appearance-settings.css"

type Swatches = { background: string; card: string; primary: string; foreground: string }

function Sample({ colors, dark }: { colors: Swatches; dark: boolean }) {
  return <div className="theme-sample" style={{ background: colors.background }}>
    <div className="theme-sample-rail" style={{ background: colors.card }}>
      <div style={{ background: colors.primary }} />
      <span style={{ background: colors.foreground }} />
      <span style={{ background: colors.foreground }} />
    </div>
    <div className="theme-sample-main">
      <div className="theme-sample-line" style={{ background: colors.foreground }} />
      <div className="theme-sample-box" style={{ background: colors.card }}>
        <div className="theme-sample-line" style={{ background: colors.foreground }} />
        <div className="theme-sample-button" style={{ background: colors.primary }} />
      </div>
      <div className="theme-sample-mode" style={{ color: colors.foreground }}>{dark ? <Moon size={11}/> : <Sun size={11}/>}</div>
    </div>
  </div>
}

export function AppearanceSettings({ preset, onPresetChange, dark, onDarkChange }: {
  preset: ThemePresetId
  onPresetChange: (preset: ThemePresetId) => void
  dark: boolean
  onDarkChange: (dark: boolean) => void
}) {
  const group = useId()
  return <Card className="panel appearance-settings">
    <header className="appearance-heading">
      <div className="appearance-heading-icon"><Palette size={20} aria-hidden="true"/></div>
      <div><h2>Appearance</h2><p className="text-muted-foreground">Personalize your workspace. Changes apply immediately and stay in this browser.</p></div>
    </header>
    <fieldset className="appearance-fieldset">
      <legend>Color mode</legend>
      <div className="appearance-mode-options">
        {([{ dark: false, label: "Light", Icon: Sun }, { dark: true, label: "Dark", Icon: Moon }]).map(mode => (
          <label key={mode.label} className="appearance-mode" data-selected={dark === mode.dark}>
            <input type="radio" name={group + "-mode"} checked={dark === mode.dark} onChange={() => onDarkChange(mode.dark)} />
            <mode.Icon size={17} aria-hidden="true"/><span>{mode.label}</span>
            {dark === mode.dark && <Check size={16} className="appearance-check" aria-hidden="true"/>}
          </label>
        ))}
      </div>
    </fieldset>
    <fieldset className="appearance-fieldset">
      <legend>Theme</legend>
      <p className="appearance-hint">All themes include a light and dark palette.</p>
      <div className="appearance-preset-grid">
        {themePresets.map(option => <label key={option.id} className="appearance-preset" data-selected={preset === option.id}>
          <input type="radio" name={group + "-preset"} aria-label={option.name} aria-describedby={group + "-" + option.id + "-description"} checked={preset === option.id} onChange={() => onPresetChange(option.id)} />
          <div className="theme-samples" aria-hidden="true"><Sample colors={option.light} dark={false}/><Sample colors={option.dark} dark/></div>
          <span className="appearance-preset-title">
            <span>{option.name}{option.id === defaultThemePreset && <span className="appearance-default">Default</span>}</span>
            {preset === option.id && <Check size={17} className="appearance-check" aria-hidden="true"/>}
          </span>
          <span className="appearance-description" id={group + "-" + option.id + "-description"}>{option.description}</span>
        </label>)}
      </div>
    </fieldset>
  </Card>
}
