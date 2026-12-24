"""Protect the offline, reusable vector identity and theme contrast."""
from pathlib import Path
from runpy import run_path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SVG_NS = "{http://www.w3.org/2000/svg}"


def test_brand_assets_are_deterministic_and_self_contained():
    generator = run_path(str(ROOT / "scripts/brand-assets.py"))
    assets = generator["assets"]()
    directory = ROOT / "frontend/src/assets/brand"
    assert set(assets) == {"mark-light.svg", "mark-dark.svg", "wordmark-light.svg",
                           "wordmark-dark.svg", "favicon.svg"}
    assert (directory / "geometry.ts").read_text() == generator["geometry"]()
    for name, expected in assets.items():
        svg = (directory / name).read_text()
        assert svg == expected
        root = ET.fromstring(svg)
        assert root.tag == SVG_NS + "svg"
        assert root.attrib["role"] == "img"
        assert root.find(SVG_NS + "title").text.startswith("JobAgent")
        assert root.attrib["viewBox"] == ("0 0 178 40" if name.startswith("wordmark") else "0 0 40 40")
        for node in root.iter():
            assert node.tag in {SVG_NS + tag for tag in ("svg", "title", "g", "path", "style", "rect", "defs", "linearGradient", "stop")}
            assert not any(key.endswith("href") or key.startswith("on") for key in node.attrib)
        assert "<text" not in svg and "font-family" not in svg and "url(" not in svg.replace("url(#match-gradient)", "")
        if name == "favicon.svg":
            assert "prefers-color-scheme" not in svg
            assert root.find(SVG_NS + "rect") is None
            assert not any("transform" in node.attrib for node in root.iter())
            mark, match = root.findall(SVG_NS + "path")[:2]
            assert mark.attrib["fill"] == "#ffffff"
            assert mark.attrib["stroke"] == "#30364b"
            assert match.attrib["stroke"] == "url(#match-gradient)"
            gradient = root.find(SVG_NS + "defs/" + SVG_NS + "linearGradient")
            assert gradient.attrib["id"] == "match-gradient"
            assert [stop.attrib["stop-color"] for stop in gradient] == ["#078ef2", "#8629ee"]
            for background in ("#e0e3e7", "#ffffff", "#202124", "#303134"):
                assert max(contrast(mark.attrib["fill"], background),
                           contrast(mark.attrib["stroke"], background)) >= 3
        else:
            # Every variant reuses the original J and match geometry.
            mark, match = root.findall(SVG_NS + "path")[:2]
        assert mark.attrib["d"] == generator["MONOGRAM"]
        assert match.attrib["d"] == generator["MATCH"]


def luminance(color):
    components = [int(color[index:index+2], 16) / 255 for index in (1, 3, 5)]
    return sum(weight * (value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
               for weight, value in zip((0.2126, 0.7152, 0.0722), components))


def contrast(first, second):
    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def test_brand_contrast_on_catppuccin_sidebar_and_page():
    directory = ROOT / "frontend/src/assets/brand"
    for mode, surfaces in (("light", ("#e6e9ef", "#eff1f5", "#ffffff")),
                           ("dark", ("#11111b", "#181825", "#1e1e2e"))):
        root = ET.parse(directory / f"wordmark-{mode}.svg").getroot()
        mark, match = root.findall(SVG_NS + "path")[:2]
        text_colors = [group.attrib["stroke"] for group in root.findall(SVG_NS + "g/" + SVG_NS + "g")]
        assert len(text_colors) == 2
        for background in surfaces:
            assert contrast(mark.attrib["fill"], background) >= 3
            assert contrast(match.attrib["stroke"], background) >= 3
            assert all(contrast(color, background) >= 4.5 for color in text_colors)
