# Dashboard theme

The default theme is the TweakCN [Catppuccin preset](https://tweakcn.com/editor/theme?theme=catppuccin), with a few foreground contrast corrections. The app uses standard shadcn/Tailwind semantic color tokens.

To change the default palette for your checkout, export the CSS from the TweakCN editor and copy its variable declarations into `src/theme.css`. Put light theme variables in `:root` and dark variables in `:root[data-theme=dark]` (the app's theme toggle), rather than TweakCN's usual `.dark` selector. The app also uses `--font-ui`, `--font-code` (locally available fallback fonts) and `--radius`. Keep the remaining semantic variables and Tailwind mapping in `src/style.css` unchanged; semantic success/warning colors are independent of chart palettes.

Check contrast after swapping a palette: primary buttons, primary foreground, regular and muted text, accent text and sidebar text must meet at least WCAG AA 4.5:1. Run `npm --prefix frontend test` and build with `npm --prefix frontend run build` from the project root. The normal service update script rebuilds the dashboard. No remote fonts or UI dependencies are needed at runtime.
