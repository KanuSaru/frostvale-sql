"""Accessibility check: axe-core on the real page in its main states, at 1280px and 400px.

    python e2e/test_a11y.py              # starts the API and the site like test_site.py
    python e2e/test_a11y.py --no-servers # both already running

It runs axe with the WCAG 2.0/2.1 A and AA rules and fails on any serious or critical
violation. Every violation is printed with its selectors and help URL. axe-core is a pinned
version, downloaded once and checked against its SHA-256 before it's injected.
"""
import hashlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_site import SITE, answer, start_servers, title  # noqa: E402

AXE_VERSION = "4.10.2"
AXE_URL = f"https://cdn.jsdelivr.net/npm/axe-core@{AXE_VERSION}/axe.min.js"
AXE_SHA256 = "b511cd9dec01c76f4b2ad1723b66b6db37d4c2eb4ed199076e1829d9ee7b75e3"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
FAIL_ON = {"serious", "critical"}

# Rules turned off for one selector, each with the reason. Keep this short.
EXCLUDE: list[str] = []


def axe_source() -> str:
    cache = Path(tempfile.gettempdir()) / f"axe-core-{AXE_VERSION}.min.js"
    if not cache.exists():
        with urllib.request.urlopen(AXE_URL, timeout=60) as res:
            data = res.read()
        if hashlib.sha256(data).hexdigest() != AXE_SHA256:
            raise RuntimeError(f"axe-core {AXE_VERSION} from {AXE_URL} doesn't match its pinned SHA-256")
        cache.write_bytes(data)
    data = cache.read_bytes()
    if hashlib.sha256(data).hexdigest() != AXE_SHA256:
        cache.unlink()
        raise RuntimeError(f"cached {cache} doesn't match the pinned SHA-256; run again")
    return data.decode()


def check(page, state: str, failures: list):
    if not page.evaluate("typeof window.axe !== 'undefined'"):
        page.add_script_tag(content=axe_source())
    page.wait_for_timeout(300)  # let transitions finish so colours are final
    result = page.evaluate(
        """([tags, exclude]) => axe.run({ include: [document], exclude: exclude.map(s => [s]) },
                                        { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] })""",
        [TAGS, EXCLUDE],
    )
    for v in result["violations"]:
        bad = v["impact"] in FAIL_ON
        print(f"[{state}] {v['impact']:>8} {v['id']}: {v['help']}\n          {v['helpUrl']}")
        for node in v["nodes"]:
            print(f"            {' '.join(map(str, node['target']))}")
            summary = (node.get("failureSummary") or "").replace("\n", " ")
            if summary:
                print(f"              {summary[:300]}")
        if bad:
            failures.append(f"{state}: {v['id']} ({len(v['nodes'])})")
    if not result["violations"]:
        print(f"[{state}] no violations")


def run_viewport(p, width: int, failures: list):
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": width, "height": 900})
    at = lambda s: f"{width}px {s}"

    # a guest on Challenges
    page.goto(SITE)
    expect(page.locator("#caseTitle")).to_have_text(title(1))
    check(page, at("guest, Challenges"), failures)

    if width >= 1280:
        page.click("#sideTabs button[data-side=guide]")
        expect(page.locator("#guideSide")).to_be_visible()
        check(page, at("SQL guide pane"), failures)
        page.click("#sideTabs button[data-side=levels]")

    page.click("#tab-leaderboard")
    expect(page.locator("#panel-leaderboard")).to_be_visible()
    check(page, at("guest, Leaderboard"), failures)

    page.click("#tab-groups")
    expect(page.locator("#panel-groups")).to_be_visible()
    check(page, at("guest, Teams & classes"), failures)

    # join: the access-code box shows
    page.click("#tab-challenges")
    page.fill("#aliasInput", f"A11y{width}")
    page.click("#joinBtn")
    expect(page.locator("#tokenBox")).to_be_visible()
    check(page, at("joined, access code"), failures)

    # a wrong answer, with the rows marked
    once = answer(1).strip().rstrip(";")
    page.fill("#sql", f"SELECT * FROM ({once}) UNION ALL SELECT * FROM ({once})")
    page.click("#submitBtn")
    expect(page.locator("#verdict")).to_contain_text("Not yet.")
    check(page, at("wrong answer"), failures)

    page.click("#tab-leaderboard")
    expect(page.locator("#panel-leaderboard")).to_be_visible()
    check(page, at("joined, Leaderboard"), failures)

    page.click("#tab-groups")
    expect(page.locator("#panel-groups")).to_be_visible()
    check(page, at("joined, Teams & classes"), failures)

    # the share box
    page.click("#tab-challenges")
    page.click("#shareBtn")
    expect(page.locator("#shareBox")).to_be_visible()
    page.wait_for_function("document.getElementById('shareImg').naturalWidth === 1200")
    check(page, at("share box"), failures)
    page.click("#shareCloseBtn")

    # Spanish, as a new visitor with a Spanish browser
    es = browser.new_page(viewport={"width": width, "height": 900}, locale="es-ES")
    es.goto(SITE + "es/")
    expect(es.locator("#caseTitle")).to_have_text(title(1, "es"))
    check(es, at("Spanish, Challenges"), failures)

    # the About page, in both languages
    for path, label, locale in (("about/", "About", "en-US"), ("es/about/", "Spanish, About", "es-ES")):
        about = browser.new_page(viewport={"width": width, "height": 900}, locale=locale)
        about.goto(SITE + path)
        check(about, at(label), failures)

    browser.close()


def run():
    axe_source()  # fail early if it can't be fetched
    failures: list[str] = []
    with sync_playwright() as p:
        for width in (1280, 400):
            run_viewport(p, width, failures)
    if failures:
        raise SystemExit("serious or critical accessibility violations:\n  " + "\n  ".join(failures))
    print("a11y ok")


if __name__ == "__main__":
    if "--no-servers" in sys.argv:
        run()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            procs = start_servers(Path(tmp))
            try:
                run()
            finally:
                for proc in procs:
                    proc.terminate()
