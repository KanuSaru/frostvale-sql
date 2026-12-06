"""Write the season-dependent SEO files from the newest season's season.json:

- docs/llms.txt: a plain-text summary of the site for AI assistants (llmstxt.org)
- the JSON-LD block in docs/index.html, between <!-- seo:start --> and <!-- seo:end -->

Usage, from the repo root (standard library only):

    python tools/seo/make_seo.py           # rewrite both
    python tools/seo/make_seo.py --check   # exit 1 if either is out of date (backend/tests/test_seo.py runs this)

Run it after adding a season. It reads only season.json (levels, concepts, dates, points),
never the answer key or the hidden data. It publishes each level's topics but no challenge
titles or statements. The site hides even the topics until a season opens; they're public in
the repo's season.json anyway, so llms.txt reveals nothing new.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEASONS = ROOT / "backend" / "seasons"
INDEX = ROOT / "docs" / "index.html"
LLMS = ROOT / "docs" / "llms.txt"

SITE = "https://frostvale.erickdonado.com/"
REPO = "https://github.com/KanuSaru/frostvale-sql"
AUTHOR = {"@type": "Person", "name": "KanuSaru", "url": "https://github.com/KanuSaru"}
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
}
START, END = "<!-- seo:start -->", "<!-- seo:end -->"


def newest_season() -> dict:
    seasons = [json.loads(p.read_text(encoding="utf-8")) for p in SEASONS.glob("*/season.json")]
    return max(seasons, key=lambda s: datetime.fromisoformat(s["start"]))


def unique(items):
    seen = []
    for x in items:
        if x not in seen:
            seen.append(x)
    return seen


def levels(season: dict, lang: str):
    """(name, points, count, concepts) per level, in the season's order."""
    out = []
    for lv in season["levels"]:
        cs = [c for c in season["challenges"] if c["level"] == lv["id"]]
        concepts = unique(x for c in cs for x in c["concepts"][lang])
        out.append((lv["name"][lang], lv["points"], len(cs), concepts))
    return out


def day(iso: str, lang: str) -> str:
    d = datetime.fromisoformat(iso)
    month = MONTHS[lang][d.month - 1]
    return f"{month} {d.day}, {d.year}" if lang == "en" else f"{d.day} de {month} de {d.year}"


def jsonld(season: dict) -> str:
    teaches = unique(x for c in season["challenges"] for x in c["concepts"]["en"])
    description = (f"A free Christmas SQL challenge in English and Spanish: {len(season['challenges'])} challenges in "
                   "Santa's workshop, from a basic SELECT to WITH RECURSIVE, with a live leaderboard, teams and classes.")
    graph = [
        {"@type": "WebSite", "@id": SITE + "#website", "url": SITE, "name": "Frostvale SQL", "alternateName": "Frostvale",
         "inLanguage": ["en", "es"], "description": description, "publisher": AUTHOR},
        {"@type": ["WebApplication", "LearningResource"], "@id": SITE + "#app", "name": "Frostvale SQL", "url": SITE,
         "description": description, "applicationCategory": "EducationalApplication", "operatingSystem": "Any (web browser)",
         "browserRequirements": "Requires JavaScript", "inLanguage": ["en", "es"], "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "learningResourceType": "Interactive SQL challenges", "educationalLevel": "Beginner to advanced",
         "teaches": teaches, "image": SITE + "og.png", "author": AUTHOR, "license": "https://opensource.org/licenses/MIT"},
        {"@type": "Event", "@id": SITE + "#" + season["id"], "name": f"Frostvale SQL: {season['name']['en']} season",
         "description": description, "startDate": season["start"], "endDate": season["end"],
         "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode", "eventStatus": "https://schema.org/EventScheduled",
         "location": {"@type": "VirtualLocation", "url": SITE}, "image": [SITE + "og.png"], "inLanguage": ["en", "es"],
         "isAccessibleForFree": True, "organizer": AUTHOR,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD", "availability": "https://schema.org/InStock", "url": SITE}},
    ]
    body = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=1)
    return f'{START}\n<script type="application/ld+json">\n{body}\n</script>\n{END}'


def llms(season: dict) -> str:
    n = len(season["challenges"])
    en, es = levels(season, "en"), levels(season, "es")
    top = sum(points * count for _, points, count, _ in en)
    top_es = f"{top:,}".replace(",", ".")  # 3.700 in Spanish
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
- Levels: {lv_en}. Maximum: {top:,} points.
- Each challenge scores once and failed attempts cost nothing. The first hint is free; the second takes {penalty}% off that challenge. Ties go to whoever reached the score first.

Topics by level:

{topics_en}

## Links

- [Play in English]({SITE}): the challenges, leaderboard, teams and classes
- [Jugar en español]({SITE}?lang=es): the same site in Spanish
- [Source code and documentation]({REPO}): how it works, how to run it, MIT license
- [Documentación en español]({REPO}/blob/main/README.es.md)

## En español

> Un reto de SQL navideño y gratuito, en español e inglés: {n} retos en el taller de Santa, desde un SELECT básico hasta WITH RECURSIVE. Se juega cada año del 1 de diciembre al 1 de enero, hora de Colombia (UTC−5), con clasificación en vivo, equipos y clases.

- Temporada {season['name']['es']}: del {day(season['start'], 'es')} al {day(season['end'], 'es')}, a las 00:00 hora de Colombia (UTC−5).
- Niveles: {lv_es}. Máximo: {top_es} puntos.
- Las consultas usan SQLite. Cada respuesta se verifica también con datos ocultos. Para unirse basta un alias: sin correo ni contraseña.

Temas por nivel:

{topics_es}
"""


def outputs() -> dict:
    season = newest_season()
    html = INDEX.read_text(encoding="utf-8")
    block = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
    if not block.search(html):
        raise SystemExit(f"{INDEX} has no {START} … {END} block")
    return {INDEX: block.sub(lambda m: jsonld(season), html), LLMS: llms(season)}


def main(check: bool = False) -> list:
    """The files that differ from what they should be; written unless check is set."""
    wanted = outputs()
    stale = [path for path, text in wanted.items() if not path.exists() or path.read_text(encoding="utf-8") != text]
    if not check:
        for path in stale:
            path.write_text(wanted[path], encoding="utf-8")
    return stale


if __name__ == "__main__":
    check = "--check" in sys.argv
    stale = main(check)
    for path in stale:
        print(("out of date: " if check else "wrote ") + str(path.relative_to(ROOT)))
    sys.exit(1 if check and stale else 0)
