# Local TweakCN theme presets

Elegant Luxury, Twitter, Supabase, Amber Minimal and Solar Dusk are adapted from the corresponding
presets in [TweakCN's theme-presets.ts](https://github.com/jnsahaj/tweakcn/blob/a3b47b37cba97dd637de517aab52c45ec0f83456/utils/theme-presets.ts)
(blob `f5112cf34322c21976ff6ddf3597fa01dbd0395b`). The source provides
these palettes under Apache-2.0; the full license is in
[`../../TWEAKCN-LICENSE`](../../TWEAKCN-LICENSE).
The palette files translate the upstream token maps to CSS; several primary,
muted, accent and destructive colors are adjusted for readable text on
JobAgent's actual surfaces. Catppuccin remains the app's default
(`../theme.css`). Font names are local fallbacks only: no fonts, images or
theme assets are downloaded at runtime.

## Add or replace a preset

1. Export CSS from the desired [TweakCN theme](https://tweakcn.com/editor/theme).
   Copy **only** the standard shadcn color tokens, plus optional local
   `--font-ui`, `--font-code` and `--radius`, to a new file here.
   Replace its light selector with `:root[data-preset="your-id"]` and its dark
   selector with `:root[data-preset="your-id"][data-theme=dark]`. Import it
   from `presets.css`; do not change the layout or put personal information
   in theme CSS.
2. Add an entry to `../lib/theme-presets.ts` using the same ID, display name,
   and the light/dark preview colors from the CSS file. This makes it
   available under **Settings → Appearance**.
3. Ensure each foreground/background pair has at least 4.5:1 contrast,
   including the primary hover/highlight and destructive alert mixes. Run
   `npm test`, `npm run lint` and `npm run build` in `frontend`. All current
   components already consume the shared semantic variables.

Palette selection and light/dark mode are separate local browser preferences.
A missing or unknown preset falls back to Catppuccin.

Retired saved selections are migrated automatically: Graphite → Elegant Luxury;
Amethyst Haze → Supabase; Tangerine → Solar Dusk. The separate light/dark preference is retained.
