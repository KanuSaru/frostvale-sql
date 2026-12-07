"""The generated pages stay in step with docs/index.html, i18n.js, the season and each other.

After changing docs/index.html or i18n.js, or adding a season, `python tools/pages/make_pages.py`
(from the repo root) rewrites the pages; this test fails until that's done.
"""
import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

spec = importlib.util.spec_from_file_location("make_pages", ROOT / "tools" / "pages" / "make_pages.py")
make_pages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_pages)

SITE = make_pages.SITE


def page_url(path: Path) -> str:
    """The public address of a docs/…/index.html."""
    rel = path.relative_to(DOCS).parent.as_posix()
    return f"{SITE}/" if rel == "." else f"{SITE}/{rel}/"


def test_generated_pages_are_up_to_date():
    changed = make_pages.main(check=True)
    assert not changed, f"run `python tools/pages/make_pages.py`: {[str(p.relative_to(ROOT)) for p in changed]}"


def test_every_page_names_itself_and_its_twin():
    pages = sorted(DOCS.glob("**/index.html"))
    assert len(pages) > 30
    for page in pages:
        html = page.read_text(encoding="utf-8")
        here = page_url(page)
        assert f'<link rel="canonical" href="{here}">' in html, page
        es = here.startswith(f"{SITE}/es/")
        assert f'<html lang="{"es" if es else "en"}">' in html, page
        for hreflang in ("en", "es"):
            twin = re.search(rf'hreflang="{hreflang}" href="([^"]+)"', html).group(1)
            assert (DOCS / twin.removeprefix(SITE + "/") / "index.html").exists(), (page, twin)


def test_jsonld_describes_the_newest_season():
    season = make_pages.newest_season()
    for home in (DOCS / "index.html", DOCS / "es" / "index.html"):
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', home.read_text(encoding="utf-8"), re.S)
        event = next(x for x in json.loads(block.group(1))["@graph"] if x["@type"] == "Event")
        assert (event["startDate"], event["endDate"]) == (season["start"], season["end"])


def test_challenge_pages_give_nothing_away():
    """A challenge's page is generic: no title from any season (they unlock day by day), no JSON-LD."""
    titles = {c["title"][lang] for season in make_pages.seasons() for c in season["challenges"] for lang in ("en", "es")}
    pages = sorted(DOCS.glob("challenges/*/index.html")) + sorted(DOCS.glob("es/challenges/*/index.html"))
    assert pages
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert "application/ld+json" not in html, page
        leaked = [t for t in titles if t in html]
        assert not leaked, (page, leaked)


def test_spanish_pages_are_spanish_before_any_script():
    S = make_pages.strings()
    html = (DOCS / "es" / "index.html").read_text(encoding="utf-8")
    for key in ("joinTitle", "tabLeaderboard", "skipLink"):
        assert f">{S['es'][key]}<" in html, key
    assert 'placeholder="Alias (3 to 24 characters)"' not in html
    assert f'<meta property="og:image:alt" content="{S["es"]["ogImageAlt"]}">' in html


def test_sitemap_lists_the_home_and_about_pages():
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    listed = {loc.text for loc in ET.parse(DOCS / "sitemap.xml").getroot().findall("s:url/s:loc", ns)}
    assert listed == {f"{SITE}/", f"{SITE}/es/", f"{SITE}/about/", f"{SITE}/es/about/"}
    assert f"Sitemap: {SITE}/sitemap.xml" in (DOCS / "robots.txt").read_text(encoding="utf-8")
