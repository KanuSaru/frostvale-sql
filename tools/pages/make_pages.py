"""Write the pages GitHub Pages serves, from docs/index.html, docs/js/i18n.js and the seasons.

Addresses follow erickdonado.com: English at the root, Spanish under /es/ with the same names,
one folder per page, trailing slashes. Every address is a real file, so a link to any view loads
normally (no 404 page fallback) and has its own title, canonical URL and language links.

- docs/index.html is hand-written, except its head block between <!-- page:start --> and
  <!-- page:end -->: title, description, canonical, language links, Open Graph and, on the two home
  pages, the JSON-LD describing the site, the app and the newest season.
- Copies of it, one per view: es/, challenges/N/, leaderboard/, groups/, and the same under es/.
  app.js reads the view from the address. The /es/ copies carry the Spanish interface text already,
  so they read as Spanish before any script runs (and to crawlers that run none).
- about/ and es/about/: plain pages about the game, from the about* and faq* strings in i18n.js.
- llms.txt (a summary for AI assistants, llmstxt.org) and sitemap.xml.

Usage, from the repo root (standard library only):

    python tools/pages/make_pages.py           # rewrite whatever is out of date
    python tools/pages/make_pages.py --check   # exit 1 if anything is (backend/tests/test_pages.py runs this)

Run it after changing docs/index.html or i18n.js, and after adding a season.

It reads only season.json (levels, concepts, dates, points), never the answer key or the hidden
data. llms.txt lists each level's topics but no challenge titles or statements. The site hides even
the topics until a season opens; they're public in the repo's season.json anyway.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
SEASONS = ROOT / "backend" / "seasons"
INDEX = DOCS / "index.html"

SITE = "https://frostvale.erickdonado.com"
REPO = "https://github.com/KanuSaru/frostvale-sql"
AUTHOR = {"@type": "Person", "name": "KanuSaru", "url": "https://github.com/KanuSaru"}
LANGS = ("en", "es")
LOCALE = {"en": "en_US", "es": "es_CO"}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
}
START, END = "<!-- page:start: written by tools/pages/make_pages.py -->", "<!-- page:end -->"
BLOCK = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)


# ---------- inputs ----------
def seasons() -> list:
    return [json.loads(p.read_text(encoding="utf-8")) for p in SEASONS.glob("*/season.json")]


def newest_season() -> dict:
    return max(seasons(), key=lambda s: datetime.fromisoformat(s["start"]))


def strings() -> dict:
    """The interface strings in docs/js/i18n.js, where each entry is `key: "a JSON string",`."""
    text = (DOCS / "js" / "i18n.js").read_text(encoding="utf-8")
    out = {}
    for lang in LANGS:
        start = text.index(f"\n  {lang}: {{\n")
        block = text[start:text.index("\n  },", start)]
        out[lang] = {k: json.loads(v) for k, v in re.findall(r'^\s+(\w+): ("(?:\\.|[^"\\])*")', block, re.M)}
        out[lang].update({k: json.loads(v) for k, v in re.findall(r', (\w+): ("(?:\\.|[^"\\])*")', block)})
    return out


# ---------- helpers ----------
def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fmt(s: str, **params) -> str:
    """Fill {name} placeholders, as t() does in app.js."""
    return re.sub(r"\{(\w+)\}", lambda m: str(params[m.group(1)]), s)


def url(lang: str, path: str) -> str:
    return f"{SITE}/{'es/' if lang == 'es' else ''}{path}"


def file_for(lang: str, path: str) -> Path:
    return DOCS / ("es" if lang == "es" else "") / path / "index.html"


def day(iso: str, lang: str) -> str:
    d = datetime.fromisoformat(iso)
    month = MONTHS[lang][d.month - 1]
    return f"{month} {d.day}, {d.year}" if lang == "en" else f"{d.day} de {month} de {d.year}"


def levels(season: dict, lang: str):
    """(name, points, count, concepts) per level, in the season's order."""
    out = []
    for lv in season["levels"]:
        cs = [c for c in season["challenges"] if c["level"] == lv["id"]]
        concepts = list(dict.fromkeys(x for c in cs for x in c["concepts"][lang]))
        out.append((lv["name"][lang], lv["points"], len(cs), concepts))
    return out


def top_points(season: dict, lang: str) -> str:
    top = sum(points * count for _, points, count, _ in levels(season, "en"))
    return f"{top:,}" if lang == "en" else f"{top:,}".replace(",", ".")


# ---------- head ----------
def jsonld(season: dict) -> str:
    teaches = list(dict.fromkeys(x for c in season["challenges"] for x in c["concepts"]["en"]))
    description = (f"A free Christmas SQL challenge in English and Spanish: {len(season['challenges'])} challenges in "
                   "Santa's workshop, from a basic SELECT to WITH RECURSIVE, with a live leaderboard, teams and classes.")
    home = SITE + "/"
    graph = [
        {"@type": "WebSite", "@id": home + "#website", "url": home, "name": "Frostvale SQL", "alternateName": "Frostvale",
         "inLanguage": ["en", "es"], "description": description, "publisher": AUTHOR},
        {"@type": ["WebApplication", "LearningResource"], "@id": home + "#app", "name": "Frostvale SQL", "url": home,
         "description": description, "applicationCategory": "EducationalApplication", "operatingSystem": "Any (web browser)",
         "browserRequirements": "Requires JavaScript", "inLanguage": ["en", "es"], "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "learningResourceType": "Interactive SQL challenges", "educationalLevel": "Beginner to advanced",
         "teaches": teaches, "image": home + "og.png", "author": AUTHOR, "license": "https://opensource.org/licenses/MIT"},
        {"@type": "Event", "@id": home + "#" + season["id"], "name": f"Frostvale SQL: {season['name']['en']} season",
         "description": description, "startDate": season["start"], "endDate": season["end"],
         "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode", "eventStatus": "https://schema.org/EventScheduled",
         "location": {"@type": "VirtualLocation", "url": home}, "image": [home + "og.png"], "inLanguage": ["en", "es"],
         "isAccessibleForFree": True, "organizer": AUTHOR,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD", "availability": "https://schema.org/InStock", "url": home}},
    ]
    body = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=1)
    return f'<script type="application/ld+json">\n{body}\n</script>\n'


def head_block(lang: str, path: str, title: str, description: str, image_alt: str, extra: str = "") -> str:
    other = "es" if lang == "en" else "en"
    return (f"{START}\n"
            f"<title>{esc(title)}</title>\n"
            f'<meta name="description" content="{esc(description)}">\n'
            f'<link rel="canonical" href="{url(lang, path)}">\n'
            f'<link rel="alternate" hreflang="en" href="{url("en", path)}">\n'
            f'<link rel="alternate" hreflang="es" href="{url("es", path)}">\n'
            f'<link rel="alternate" hreflang="x-default" href="{url("en", path)}">\n'
            f'<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(description)}">\n'
            f'<meta property="og:url" content="{url(lang, path)}">\n'
            f'<meta property="og:locale" content="{LOCALE[lang]}">\n'
            f'<meta property="og:locale:alternate" content="{LOCALE[other]}">\n'
            f'<meta property="og:image:alt" content="{esc(image_alt)}">\n'
            f"{extra}{END}")


def with_head(html: str, lang: str, block: str) -> str:
    if not BLOCK.search(html):
        raise SystemExit(f"{INDEX} has no {START} … {END} block")
    html = BLOCK.sub(lambda m: block, html)
    return re.sub(r'<html lang="\w+">', f'<html lang="{lang}">', html, count=1)


# ---------- the app's pages ----------
def spanish(html: str, es: dict) -> str:
    """The interface text app.js would put in, for the /es/ copies: data-i18n, data-i18n-html, -placeholder, -aria."""
    def text(m):
        return m.group(1) + esc(es[m.group(3)]).replace("&quot;", '"') + m.group(5)
    html = re.sub(r'(<(\w+)\b[^>]*\sdata-i18n="(\w+)"[^>]*>)([^<]*)(</\2>)', text, html)
    html = re.sub(r'(<(\w+)\b[^>]*\sdata-i18n-html="(\w+)"[^>]*>)(.*?)(</\2>)',
                  lambda m: m.group(1) + es[m.group(3)] + m.group(5), html, flags=re.S)

    def tag(m):
        t = m.group(0)
        if k := re.search(r'\sdata-i18n-placeholder="(\w+)"', t):
            t = re.sub(r'\splaceholder="[^"]*"', f' placeholder="{esc(es[k.group(1)])}"', t)
        if k := re.search(r'\sdata-i18n-aria="(\w+)"', t):
            t = re.sub(r'\s(aria-label|title)="[^"]*"', lambda a: f' {a.group(1)}="{esc(es[k.group(1)])}"', t)
        return t
    html = re.sub(r"<\w+\s[^>]*data-i18n-(?:placeholder|aria)=[^>]*>", tag, html)
    html = html.replace('data-lang="en" aria-pressed="true"', 'data-lang="en" aria-pressed="false"')
    html = html.replace('data-lang="es" aria-pressed="false"', 'data-lang="es" aria-pressed="true"')
    return html.replace('href="/about/" id="aboutLink"', 'href="/es/about/" id="aboutLink"')


def app_pages(template: str, S: dict, season: dict) -> dict:
    count = max(len(s["challenges"]) for s in seasons())
    out = {}
    for lang in LANGS:
        s = S[lang]
        views = [("", s["pageTitle"]), ("leaderboard/", s["tabLeaderboard"]), ("groups/", s["tabGroups"])]
        views += [(f"challenges/{n}/", fmt(s["pageChallenge"], n=n)) for n in range(1, count + 1)]
        for path, name in views:
            title = name if path == "" else f"{name} – Frostvale SQL"
            block = head_block(lang, path, title, s["metaDescription"], s["ogImageAlt"], jsonld(season) if path == "" else "")
            html = with_head(template, lang, block)
            out[file_for(lang, path)] = spanish(html, s) if lang == "es" else html
    return out


# ---------- the About pages ----------
def about_page(template: str, lang: str, S: dict, season: dict) -> str:
    s = S[lang]
    head = with_head(template[:template.index("</head>")], lang, head_block(lang, "about/", s["aboutPageTitle"], s["aboutDescription"], s["ogImageAlt"]))
    scene = re.search(r'    <svg class="scene".*?</svg>\n', template, re.S).group(0)
    home = "/es/" if lang == "es" else "/"
    current = {lang: ' aria-current="page"'}
    lvls = "\n".join(f"        <li>{fmt(s['aboutLevel'], name=name, count=count, points=points)}</li>"
                     for name, points, count, _ in levels(season, lang))
    faq = "\n".join(f"""        <div>
          <h3>{s[f'faq{k}Q']}</h3>
          <p>{s[f'faq{k}A']}</p>
        </div>""" for k in ("Need", "Sql", "Score", "Others", "After", "Free"))
    return f"""{head}</head>
<body class="page-about">
<div class="wrap">
  <header>
    <div class="topline">
      <a class="back" href="{home}">← {s['aboutBack']}</a>
      <nav class="lang-switch" aria-label="Language / Idioma">
        <a href="/about/" lang="en" hreflang="en"{current.get('en', '')}>EN</a>
        <a href="/es/about/" lang="es" hreflang="es"{current.get('es', '')}>ES</a>
      </nav>
    </div>
    <h1>{s['aboutTitle']}</h1>
    <p class="lede">{s['faqWhatA']}</p>
{scene}  </header>

  <main class="about-main">
    <section class="season-box" aria-labelledby="seasonTitle">
      <h2 id="seasonTitle">{fmt(s['aboutSeason'], name=season['name'][lang])}</h2>
      <p>{fmt(s['aboutDates'], start=day(season['start'], lang), end=day(season['end'], lang))}</p>
      <ul>
{lvls}
      </ul>
      <p>{fmt(s['aboutMax'], max=top_points(season, lang))}</p>
      <a class="button primary" href="{home}">{s['aboutPlay']}</a>
    </section>

    <section class="about" aria-labelledby="faqTitle">
      <h2 id="faqTitle">{s['aboutFaq']}</h2>
      <div class="faq">
{faq}
      </div>
    </section>
  </main>

  <footer>
    <span>{s['madeBy']} <a href="https://github.com/KanuSaru" rel="noopener">KanuSaru</a> · <a href="{REPO}" rel="noopener">{s['source']}</a></span>
  </footer>
</div>
<script>
// As on the app's pages: the visitor's language is the one chosen before, else the browser's first of Spanish
// and English, else English; crawlers keep the address. The switch here remembers the choice too.
(() => {{
  const key = "frostvale-lang", here = location.pathname.startsWith("/es/") ? "es" : "en";
  let saved = null;
  try {{ saved = JSON.parse(localStorage.getItem(key)); }} catch (e) {{}}
  const want = saved === "es" || saved === "en" ? saved
    : /bot|crawl|spider|slurp|google|bing|yandex|baidu|lighthouse|facebookexternalhit/i.test(navigator.userAgent) ? here
    : (navigator.languages?.length ? navigator.languages : [navigator.language || ""]).map(c => c.slice(0, 2).toLowerCase()).find(c => c === "es" || c === "en") || "en";
  if (want !== here) location.replace(want === "es" ? "/es/about/" : "/about/");
  document.querySelectorAll(".lang-switch a").forEach(a => a.addEventListener("click", () => {{
    try {{ localStorage.setItem(key, JSON.stringify(a.lang)); }} catch (e) {{}}
  }}));
}})();
</script>
</body>
</html>
"""


# ---------- llms.txt and the sitemap ----------
def llms(season: dict) -> str:
    n = len(season["challenges"])
    en, es = levels(season, "en"), levels(season, "es")
    penalty = round(season["hint_penalty"] * 100)
    lv_en = ", ".join(f"{name} ({points} points, {count} challenges)" for name, points, count, _ in en)
    lv_es = ", ".join(f"{name} ({points} puntos, {count} retos)" for name, points, count, _ in es)
    topics_en = "\n".join(f"- {name}: {', '.join(c)}" for name, _, _, c in en)
    topics_es = "\n".join(f"- {name}: {', '.join(c)}" for name, _, _, c in es)
    return f"""# Frostvale SQL

> A free Christmas SQL challenge in English and Spanish: {n} challenges set in Santa's workshop, from a basic SELECT to WITH RECURSIVE. It runs every year from December 1 to January 1, Colombia time (UTC−5), with a live leaderboard, teams and classes.

Frostvale SQL is a web game for practising SQL. Players write queries against a small database about Santa's workshop: elves, workshops, toys, gift orders, reindeer and sleigh routes. In Spanish the database itself is translated too, table and column names included.

- Queries use SQLite. The Try button runs a query in the browser and never counts as an attempt; Submit checks it on the server.
- Every answer is checked against the data players see and against a hidden dataset with the same tables, so typing the expected result in by hand doesn't score.
- Joining takes only an alias (a school is optional), and the player gets an access code: no email, no password, nothing to install.
- Players can play in teams of up to four, ranked on a teams leaderboard, or join a class, which has a leaderboard of its own.
- After a season ends it stays open as practice: solutions and explanations are published and answers no longer score.
- The site is free, open source (MIT license) and installable as an app; Try also works offline.

## {season['name']['en']} season

- Dates: {day(season['start'], 'en')} to {day(season['end'], 'en')}, at 00:00 Colombia time (UTC−5)
- Levels: {lv_en}. Maximum: {top_points(season, 'en')} points.
- Each challenge scores once and failed attempts cost nothing. The first hint is free; the second takes {penalty}% off that challenge. Ties go to whoever reached the score first.

Topics by level:

{topics_en}

## Links

- [Play in English]({SITE}/): the challenges, leaderboard, teams and classes
- [About Frostvale SQL]({SITE}/about/): dates, scoring and questions and answers
- [Jugar en español]({SITE}/es/): the same site in Spanish
- [Acerca de Frostvale SQL]({SITE}/es/about/): the About page in Spanish
- [Source code and documentation]({REPO}): how it works, how to run it, MIT license
- [Documentación en español]({REPO}/blob/main/README.es.md)

## En español

> Un reto de SQL navideño y gratuito, en español e inglés: {n} retos en el taller de Santa, desde un SELECT básico hasta WITH RECURSIVE. Se juega cada año del 1 de diciembre al 1 de enero, hora de Colombia (UTC−5), con clasificación en vivo, equipos y clases.

- Temporada {season['name']['es']}: del {day(season['start'], 'es')} al {day(season['end'], 'es')}, a las 00:00 hora de Colombia (UTC−5).
- Niveles: {lv_es}. Máximo: {top_points(season, 'es')} puntos.
- Las consultas usan SQLite. Cada respuesta se verifica también con datos ocultos. Para unirse basta un alias: sin correo ni contraseña.

Temas por nivel:

{topics_es}
"""


def sitemap() -> str:
    """The pages with content of their own: the home pages and the About pages (not each challenge's view)."""
    entries = []
    for path in ("", "about/"):
        alternates = "".join(f'    <xhtml:link rel="alternate" hreflang="{h}" href="{url(l, path)}"/>\n'
                             for h, l in (("en", "en"), ("es", "es"), ("x-default", "en")))
        entries += [f"  <url>\n    <loc>{url(lang, path)}</loc>\n{alternates}  </url>\n" for lang in LANGS]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
            + "".join(entries) + "</urlset>\n")


# ---------- all of it ----------
def outputs() -> dict:
    template = INDEX.read_text(encoding="utf-8")
    S, season = strings(), newest_season()
    out = app_pages(template, S, season)
    for lang in LANGS:
        out[file_for(lang, "about/")] = about_page(template, lang, S, season)
    out[DOCS / "llms.txt"] = llms(season)
    out[DOCS / "sitemap.xml"] = sitemap()
    return out


def leftovers(wanted: dict) -> list:
    """Challenge pages from a bigger season that no longer exist."""
    found = list(DOCS.glob("challenges/*/index.html")) + list(DOCS.glob("es/challenges/*/index.html"))
    return [p for p in found if p not in wanted]


def main(check: bool = False) -> list:
    """The files that differ from what they should be, or shouldn't exist; fixed unless check is set."""
    wanted = outputs()
    stale = [p for p, text in wanted.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    extra = leftovers(wanted)
    if not check:
        for p in stale:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(wanted[p], encoding="utf-8")
        for p in extra:
            p.unlink()
            p.parent.rmdir()
    return stale + extra


if __name__ == "__main__":
    check = "--check" in sys.argv
    changed = main(check)
    for p in changed:
        print(("out of date: " if check else "wrote ") + str(p.relative_to(ROOT)))
    sys.exit(1 if check and changed else 0)
