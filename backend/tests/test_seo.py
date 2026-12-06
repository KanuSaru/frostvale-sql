"""The SEO files stay in step with the season and with each other.

After adding a season, `python tools/seo/make_seo.py` (from the repo root) rewrites docs/llms.txt
and the JSON-LD block in docs/index.html; this test fails until that's done.
"""
import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

spec = importlib.util.spec_from_file_location("make_seo", ROOT / "tools" / "seo" / "make_seo.py")
make_seo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_seo)


def test_generated_files_are_up_to_date():
    stale = make_seo.main(check=True)
    assert not stale, f"run `python tools/seo/make_seo.py`: out of date: {[str(p.relative_to(ROOT)) for p in stale]}"


def test_jsonld_describes_the_newest_season():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    data = json.loads(block.group(1))
    season = make_seo.newest_season()
    event = next(x for x in data["@graph"] if x["@type"] == "Event")
    assert (event["startDate"], event["endDate"]) == (season["start"], season["end"])


def test_sitemap_matches_the_language_links():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    page = set(re.findall(r'<link rel="alternate" hreflang="[^"]+" href="([^"]+)">', html))
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    listed = {loc.text for loc in ET.parse(DOCS / "sitemap.xml").getroot().findall("s:url/s:loc", ns)}
    assert listed == page
    assert "Sitemap: https://frostvale.erickdonado.com/sitemap.xml" in (DOCS / "robots.txt").read_text(encoding="utf-8")
    assert 'rel="canonical"' not in html  # app.js sets it per language; a fixed one would fold /?lang=es into /
