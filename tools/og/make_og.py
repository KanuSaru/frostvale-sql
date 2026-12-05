"""Render the link-preview image docs/og.png from tools/og/og.html.

Usage (from the repo root, with Playwright and its Chromium installed,
e.g. the backend venv):

    python tools/og/make_og.py

The template loads only local files (docs/fonts/fonts.css, docs/favicon.svg),
so it needs no network.
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "og.html"
OUT = HERE.parents[1] / "docs" / "og.png"
WIDTH, HEIGHT = 1200, 630


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.goto(TEMPLATE.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        missing = page.evaluate(
            """() => ['40px "IM Fell English"', 'italic 40px "IM Fell English"',
                      '34px "Atkinson Hyperlegible"', '29px "JetBrains Mono"']
                     .filter(f => !document.fonts.check(f))"""
        )
        if missing:
            raise SystemExit(f"fonts did not load: {missing}")
        page.screenshot(path=str(OUT), clip={"x": 0, "y": 0, "width": WIDTH, "height": HEIGHT})
        browser.close()
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
