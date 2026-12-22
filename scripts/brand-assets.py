#!/usr/bin/env python3
"""Generate JobAgent's original vector brand assets from shared geometry.

Run python3 scripts/brand-assets.py --check to verify the checked-in SVGs.
The wordmark uses outlined geometry, not an installed or downloaded font.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "frontend/src/assets/brand"
PALETTES = {
    "light": ("#8839ef", "#1e66f5", "#4c4f69"),
    "dark": ("#cba6f7", "#89b4fa", "#cdd6f4"),
}

# The forward-cut J is a single filled silhouette. The open blue match tick
# sits in its negative space, keeping the symbol readable at favicon sizes.
MONOGRAM = "M6 4H30L25 12H19V22A15 15 0 0 1 4 37H2V30H4A8 8 0 0 0 12 22V12H6Z"
MATCH = "M23 20L28 25L37 14"

# A custom geometric logotype, with consistent stroke widths and rounded ends.
# Individual letter paths make the wordmark render exactly the same offline.
JOB = (
    "M2 3H11V16C11 19.1 9 21 6 21S1 19.1 1 16.5",
    "M21 8C17 8 15 10.5 15 14.5S17 21 21 21S27 18.5 27 14.5S25 8 21 8Z",
    "M32 2V21M32 12C33.5 9.2 35.5 8 38 8C42 8 44 10.7 44 14.5S42 21 38 21C35.2 21 33.3 19.6 32 17",
)
AGENT = (
    "M49 21L56.5 3L64 21M51.8 15H61.2",
    "M81 8V21.5C81 25 78.8 27 75 27C72.7 27 70.9 26.2 69.6 24.9M81 12C79.8 9.2 77.7 8 75 8C71 8 69 10.7 69 14.5S71 21 75 21C77.8 21 79.9 19.6 81 17",
    "M85 15H97C97 10.7 94.7 8 91 8C87.1 8 85 10.9 85 14.8S87.5 21 91.3 21C93.6 21 95.2 20.2 96.5 18.9",
    "M102 8V21M102 12C103.2 9.2 105 8 108 8C111.7 8 114 10 114 14V21",
    "M122 3V16.5C122 19.5 123.3 21 126.5 21H128M118.5 8H128",
)


def mark(primary: str, accent: str, *, adaptive: bool = False) -> str:
    css = ' class="mark"' if adaptive else ""
    match_css = ' class="match"' if adaptive else ""
    return (
        f'  <path{css} fill="{primary}" d="{MONOGRAM}"/>\n'
        f'  <path{match_css} d="{MATCH}" fill="none" stroke="{accent}" stroke-width="4.5"'
        ' stroke-linecap="round" stroke-linejoin="round"/>\n'
    )


def document(viewbox: str, contents: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" role="img" aria-labelledby="title">\n'
        f'  <title id="title">{title}</title>\n'
        f'{contents}</svg>\n'
    )


def assets() -> dict[str, str]:
    result = {}
    for mode, (primary, accent, foreground) in PALETTES.items():
        icon = mark(primary, accent)
        result[f"mark-{mode}.svg"] = document("0 0 40 40", icon, "JobAgent mark")
        wordmark = (
            '  <g transform="translate(46 5)" fill="none" stroke-width="2.8"'
            ' stroke-linecap="round" stroke-linejoin="round">\n'
        )
        # A slightly deeper Latte mauve keeps the small light wordmark above 4.5:1
        # on the Catppuccin sidebar. The mark retains the exact primary palette.
        wordmark_accent = "#7b2ad7" if mode == "light" else primary
        for color, letters in ((foreground, JOB), (wordmark_accent, AGENT)):
            wordmark += f'    <g stroke="{color}">\n'
            wordmark += "".join(f'      <path d="{letter}"/>\n' for letter in letters)
            wordmark += "    </g>\n"
        wordmark += "  </g>\n"
        result[f"wordmark-{mode}.svg"] = document("0 0 178 40", icon + wordmark, "JobAgent")
    light = PALETTES["light"]
    dark = PALETTES["dark"]
    adaptive_style = (
        '  <style>@media (prefers-color-scheme: dark) {'
        f'.mark {{ fill: {dark[0]} }} .match {{ stroke: {dark[1]} }}'
        '}</style>\n'
    )
    result["favicon.svg"] = document("0 0 40 40", adaptive_style + mark(*light[:2], adaptive=True), "JobAgent")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated SVGs are missing or out of date")
    args = parser.parse_args()
    if args.check:
        stale = [name for name, expected in assets().items()
                 if not (ROOT / name).is_file() or (ROOT / name).read_text() != expected]
        if stale:
            parser.error("stale or missing brand assets: " + ", ".join(stale))
        print("All 5 SVG brand assets match their source geometry.")
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, svg in assets().items():
        (ROOT / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
