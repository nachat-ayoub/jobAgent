# Dashboard theme

The default theme is the TweakCN [Catppuccin preset](https://tweakcn.com/editor/theme?theme=catppuccin), with a few foreground contrast corrections. The app uses standard shadcn/Tailwind semantic color tokens.

In **Settings → Appearance**, choose from the shipped Catppuccin, Elegant Luxury, Twitter, Supabase, Amber Minimal and Solar Dusk palettes in either color mode. The app remembers the selection locally, without changing backend settings.

To add another selectable TweakCN preset, follow [the isolated preset instructions](src/themes/README.md). To change the default Catppuccin palette for your checkout, export the CSS from the TweakCN editor and copy its variable declarations into `src/theme.css`, then update its preview colors in `src/lib/theme-presets.ts`. Put light theme variables in `:root` and dark variables in `:root[data-theme=dark]` (the app's theme toggle), rather than TweakCN's usual `.dark` selector. The app also uses `--font-ui`, `--font-code` (locally available fallback fonts) and `--radius`. Keep the remaining semantic variables and Tailwind mapping in `src/style.css` unchanged; semantic success/warning colors are independent of chart palettes.

Check contrast after swapping a palette: primary buttons, primary foreground, regular and muted text, accent text and sidebar text must meet at least WCAG AA 4.5:1. Run `npm --prefix frontend test`, `npm --prefix frontend run lint`, and build with `npm --prefix frontend run build` from the project root. The normal service update script rebuilds the dashboard. No remote fonts or UI dependencies are needed at runtime.
