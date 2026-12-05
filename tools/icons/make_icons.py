"""Render the app icons in docs/icons/ from docs/favicon.svg.

Usage (from the repo root, with Playwright and its Chromium installed,
e.g. the backend venv):

    python tools/icons/make_icons.py

Writes icon-192.png and icon-512.png (the favicon as drawn, rounded corners
included) and icon-512-maskable.png (the snowflake alone on a full-bleed
background, without the favicon's frame, inside the central safe zone so a
launcher can crop it to any shape).
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SVG = (ROOT / "docs" / "favicon.svg").read_text(encoding="utf-8")
OUT = ROOT / "docs" / "icons"
NIGHT = "#1e241c"

# (file name, size, maskable). The maskable safe zone is a circle with a
# diameter of 80% of the icon. The snowflake reaches about 23 of the favicon's
# 32-unit radius, so at 90% scale it spans about 65% of the icon.
ICONS = [("icon-192.png", 192, False), ("icon-512.png", 512, False), ("icon-512-maskable.png", 512, True)]
MASKABLE_SCALE = 0.90
# The favicon's rounded frame: dropped on the maskable icon, where the launcher draws the shape.
FRAME = '<rect x="3" y="3" width="58" height="58" rx="11" fill="none" stroke="#4d5d45" stroke-width="2"/>'


def page_html(size: int, maskable: bool) -> str:
    inner = round(size * MASKABLE_SCALE) if maskable else size
    svg = SVG.replace(FRAME, "") if maskable else SVG
    if maskable and svg == SVG:
        raise SystemExit("favicon.svg changed: update FRAME in make_icons.py")
    return f"""<!doctype html><html><head><style>
html, body {{ margin: 0; width: {size}px; height: {size}px; overflow: hidden;
  background: {NIGHT if maskable else "transparent"}; }}
body {{ display: grid; place-items: center; }}
svg {{ width: {inner}px; height: {inner}px; display: block; }}
</style></head><body>{svg}</body></html>"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, size, maskable in ICONS:
            page = browser.new_page(viewport={"width": size, "height": size})
            page.set_content(page_html(size, maskable), wait_until="load")
            page.screenshot(path=str(OUT / name), omit_background=not maskable,
                            clip={"x": 0, "y": 0, "width": size, "height": size})
            page.close()
            print(f"wrote {OUT / name}")
        browser.close()


if __name__ == "__main__":
    main()
