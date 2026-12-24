# JobAgent brand

The original JobAgent monogram is a forward-cut J with a distinct, open match
tick: opportunity discovery, a candidate match and moving forward. The type
lockup uses custom outlined geometric letters; it does not load fonts or
external assets.

- `mark-light.svg` / `mark-dark.svg`: stand-alone square mark, suitable for
  compact navigation and icon sizes.
- `wordmark-light.svg` / `wordmark-dark.svg`: complete JobAgent lockup for the
  expanded sidebar and other horizontal contexts. Keep its aspect ratio (178:40).
- `favicon.svg`: original transparent J/check mark in fixed white and blue-violet gradient, with a slim dark outline. It
  stays the same in all app and browser themes; the application
  lockup separately follows the dashboard theme.
- Light mode uses Catppuccin Latte mauve and blue; dark mode uses Catppuccin
  Mocha mauve and blue. The light outlined wordmark uses a deeper mauve for
  legibility over the sidebar.

The five SVGs and inline React paths share geometry in `scripts/brand-assets.py`. Edit that source, run
`python3 scripts/brand-assets.py`, and check the SVGs into Git. Run
`python3 scripts/brand-assets.py --check` to verify they are current.

All artwork is vector only. Keep clear space around the mark, avoid stretching,
and do not place the in-app mark inside an additional colored tile.
