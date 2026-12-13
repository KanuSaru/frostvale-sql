"""Browser test: the real page against the real API, in both languages.

    pip install -r backend/requirements.txt playwright && python -m playwright install chromium
    python e2e/test_site.py
    E2E_BROWSER=firefox python e2e/test_site.py   # after: python -m playwright install firefox

It copies the season with dates moved around today (so it's live), starts the API
with uvicorn and serves docs/ on port 5500. With --no-servers it assumes both are
already running (API on 127.0.0.1:8000, site on localhost:5500).
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BROWSER = os.environ.get("E2E_BROWSER", "chromium")  # chromium, firefox or webkit
sys.path.insert(0, str(ROOT / "backend"))
from app.config import Settings  # noqa: E402
from app.judge import Judge  # noqa: E402
from app.seasons import load_seasons  # noqa: E402

# Answers come from the private answer key (SEASON_SECRETS or backend/private), never from this file.
_settings = Settings()
SEASON = next(iter(load_seasons(_settings.seasons_dir, _settings.secrets_dir, _settings.season_secrets).values()))
JUDGE = Judge(SEASON)


def answer(cid, lang="en"):
    return SEASON.solutions[lang][cid]


def typed_in(cid, lang="en"):
    rows = JUDGE.expected[(lang, "visible", cid)].rows
    lit = lambda v: "NULL" if v is None else repr(v) if isinstance(v, (int, float)) else "'" + str(v).replace("'", "''") + "'"
    return " UNION ALL ".join("SELECT " + ", ".join(lit(v) for v in row) for row in rows)


def title(cid, lang="en"):
    return SEASON.by_id[cid]["title"][lang]
API = "http://127.0.0.1:8000"
SITE = "http://localhost:5500/"


def call(method, path, body=None, token=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req) as res:
        return json.loads(res.read())


def wait_for(url, seconds=30):
    for _ in range(seconds * 4):
        try:
            urllib.request.urlopen(url)
            return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"{url} didn't start")


def start_servers(tmp: Path):
    seasons = tmp / "seasons"
    shutil.copytree(ROOT / "backend" / "seasons", seasons)
    now = datetime.now(timezone.utc)
    for meta_path in seasons.glob("*/season.json"):
        meta = json.loads(meta_path.read_text())
        meta["start"] = (now - timedelta(days=2)).isoformat()
        meta["end"] = (now + timedelta(days=5)).isoformat()
        meta_path.write_text(json.dumps(meta))
    env = {**os.environ, "SEASONS_DIR": str(seasons), "DB_PATH": str(tmp / "e2e.db"), "ALLOWED_ORIGINS": "*"}
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=ROOT / "backend", env=env)
    site = subprocess.Popen([sys.executable, "-m", "http.server", "5500", "--directory", str(ROOT / "docs")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_for(API + "/api/health")
    wait_for(SITE)
    return [api, site]


def run(shots: Path | None):
    seasons = call("GET", "/api/seasons")
    sid = seasons["current"]
    with sync_playwright() as p:
        browser = getattr(p, BROWSER).launch()
        page = browser.new_page(viewport={"width": 400, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(SITE)
        expect(page.locator("#caseTitle")).to_have_text(title(1))
        expect(page.locator("#seasonPill")).to_have_text("Live")

        # schema diagram and autocomplete
        page.click("details.schema summary")
        expect(page.locator(".dg-table")).to_have_count(10)
        page.click("#sql")
        page.keyboard.type("SELECT na")
        expect(page.locator("#sqlSuggest")).to_be_visible()
        expect(page.locator("#sqlSuggest li").first).to_contain_text("name")
        page.keyboard.press("Enter")
        expect(page.locator("#sql")).to_have_value("SELECT name")

        # join and solve
        page.fill("#aliasInput", "Erick")
        page.fill("#schoolInput", "Unisimón")
        page.click("#joinBtn")
        expect(page.locator("#meView")).to_be_visible()
        page.fill("#sql", "SELECT 1")
        page.click("#submitBtn")
        expect(page.locator("#verdict")).to_contain_text("Not yet.")
        page.fill("#sql", answer(1))
        page.click("#submitBtn")
        expect(page.locator("#verdict")).to_contain_text("+100 points")
        expect(page.locator("#verdict")).to_contain_text("First to solve it!")
        expect(page.locator("#review")).to_be_visible()
        expect(page.locator("#meStats")).to_contain_text("100")
        if shots:
            page.screenshot(path=str(shots / "e2e-solved.png"), full_page=True)

        # typed-in answer fails the hidden check
        page.click(".chip[data-i='12']")
        page.fill("#sql", typed_in(13))
        page.click("#submitBtn")
        expect(page.locator("#verdict")).to_contain_text("Hidden check failed")

        # paid hint
        page.click(".chip[data-i='9']")
        expect(page.locator("#hint2Btn")).to_have_text("Hint 2 · −75 pts")
        page.click("#hintsBtn")  # the hints live in a menu
        page.click("#hint2Btn")
        expect(page.locator("#hintsMenu")).to_be_hidden()
        page.click("#hint2Yes")
        expect(page.locator("#hint2Text")).to_have_text(html.unescape(re.sub(r"<[^>]+>", "", SEASON.hints["en"][10])))
        expect(page.locator("#caseWorth")).to_contain_text("225")

        # Spanish: its own database
        page.click(".lang-switch button[data-lang=es]")
        expect(page.locator("#caseTitle")).to_have_text(title(10, "es"))
        page.click(".chip[data-i='1']")
        page.fill("#sql", answer(2, "es"))
        page.click("#submitBtn")
        expect(page.locator("#verdict")).to_contain_text("¡Correcto!")
        expect(page.locator(".dg-name").first).to_have_text(SEASON.tables["es"][0]["name"])
        page.click(".lang-switch button[data-lang=en]")

        # team
        page.click("#tab-groups")
        page.fill("#teamNameInput", "Null Pointers")
        page.click("#teamCreate button[type=submit]")
        expect(page.locator("#teamName")).to_have_text("Null Pointers")
        team_code = page.locator("#teamCode").inner_text()
        assert len(team_code) == 6

        # class with a student who gets stuck
        page.fill("#classNameInput", "SQL 8A")
        page.click("#classCreate button[type=submit]")
        expect(page.locator("#classTitle")).to_have_text("SQL 8A")
        class_code = page.locator("#classCode").inner_text()
        student = call("POST", "/api/players", {"alias": "Sofi"})["token"]
        call("POST", "/api/classes/join", {"code": class_code}, student)
        call("POST", f"/api/seasons/{sid}/submit", {"challenge_id": 1, "sql": "SELECT 1", "lang": "en"}, student)
        page.click(".class-pill")
        expect(page.locator("#progressTable")).to_contain_text("Sofi")
        expect(page.locator("#progressTable .cell.stuck span[aria-hidden]").first).to_have_text("1")
        if shots:
            page.screenshot(path=str(shots / "e2e-groups.png"), full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth") <= 400, "groups tab scrolls sideways"

        # solves count for a team only once you're on it: the teammate scores one
        call("POST", "/api/teams/join", {"code": team_code}, student)
        call("POST", f"/api/seasons/{sid}/submit", {"challenge_id": 1, "sql": answer(1), "lang": "en"}, student)

        # leaderboards
        page.click("#tab-leaderboard")
        expect(page.locator("#boardBody")).to_contain_text("Erick")
        page.click("#boardKind button[data-kind=teams]")
        expect(page.locator("#boardBody")).to_contain_text("Null Pointers")

        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 400, f"page scrolls sideways: {width}px"
        assert not errors, errors
        browser.close()
    run_wide(shots)
    run_head_and_motion()
    print("e2e ok")


def run_wide(shots: Path | None):
    """The desktop layout: Try, the Tables pane, the SQL guide, deep links, keyboard tabs,
    the access-code box, Next, Alt+arrows, the marks on a wrong answer and the share card."""
    with sync_playwright() as p:
        browser = getattr(p, BROWSER).launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors, missing = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        # every file the page asks for exists, from a nested address too (a relative path wouldn't)
        page.on("requestfinished", lambda r: r.url.startswith(SITE) and r.response() and r.response().status >= 400 and missing.append(r.url))

        # a link to one challenge opens it, without the page jumping down on load
        page.goto(SITE + "challenges/3/")
        expect(page.locator("#caseTitle")).to_have_text(title(3))
        expect(page).to_have_title(f"{title(3)} – Frostvale SQL")
        assert page.evaluate("scrollY") == 0, "the page scrolled itself on load"

        # an old #link typed in still opens, and the address becomes the new kind; Back returns
        page.evaluate("location.hash = '#challenges/5'")
        expect(page.locator("#caseTitle")).to_have_text(title(5))
        expect(page).to_have_url(SITE + "challenges/5/")
        page.go_back()
        expect(page.locator("#caseTitle")).to_have_text(title(3))

        # an old #leaderboard link opens the tab without jumping down the page
        page.goto(SITE + "#leaderboard")
        expect(page.locator("#panel-leaderboard")).to_be_visible()
        expect(page).to_have_url(SITE + "leaderboard/")
        page.wait_for_timeout(500)
        assert page.evaluate("scrollY") == 0, "a #leaderboard link scrolled the page"
        page.goto(SITE + "challenges/3/")
        expect(page.locator("#caseTitle")).to_have_text(title(3))

        # the first Tab stop skips to the challenge
        page.keyboard.press("Tab")
        expect(page.locator(".skip")).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("#case")).to_be_focused()

        # a guest on Teams & classes gets a way to join
        page.click("#tab-groups")
        page.click("#groupsGuest [data-join]")
        expect(page.locator("#aliasInput")).to_be_focused()

        # tabs move with the arrow keys
        page.focus("#tab-groups")
        page.keyboard.press("ArrowLeft")
        expect(page.locator("#tab-leaderboard")).to_be_focused()
        expect(page.locator("#panel-leaderboard")).to_be_visible()
        page.keyboard.press("Home")
        expect(page.locator("#panel-challenges")).to_be_visible()

        # Try runs in the browser with the bundled engine
        expect(page.locator("#tryBtn")).to_be_enabled(timeout=30000)
        page.fill("#sql", "SELECT 1 AS one UNION ALL SELECT 2")
        page.click("#tryBtn")
        expect(page.locator("#resultsHead")).to_have_text("Result: 2 rows")

        # the Tables pane puts names at the caret
        page.click("#sideTabs button[data-side=tables]")
        page.fill("#sql", "SELECT")
        page.focus("#sql")
        page.keyboard.press("End")
        tables = SEASON.tables["en"]
        page.click(f"#tablesList .ref-col[data-insert='{tables[1]['columns'][1]['name']}'] >> nth=0")
        page.keyboard.type(" FROM")
        page.click(f"#tablesList .ref-name[data-insert='{tables[1]['name']}']")
        expect(page.locator("#sql")).to_have_value(f"SELECT {tables[1]['columns'][1]['name']} FROM {tables[1]['name']}")
        expect(page.locator("#sqlSuggest")).to_be_hidden()

        # the warm-up walks a new player through Try before challenge 1, then gets out of the way
        page.evaluate("localStorage.removeItem('frostvale-warmup')")  # Try above already did step 1
        page.reload()
        expect(page.locator("#warmup")).to_be_visible(timeout=30000)
        page.click("#warmType")
        page.click("#tryBtn")
        expect(page.locator("#warmupSteps li.done")).to_have_count(1)
        page.fill("#sql", "SELEC 1")
        page.click("#tryBtn")
        expect(page.locator("#warmupSteps li.done")).to_have_count(2)
        table = page.locator("#warmupSteps li.now code").first.inner_text()
        page.fill("#sql", f"SELECT COUNT(*) FROM {table}")
        page.click("#tryBtn")
        page.click("#warmStart")
        expect(page.locator("#warmup")).to_be_hidden()
        expect(page.locator("#caseTitle")).to_have_text(title(1))
        page.goto(SITE + "challenges/3/")
        expect(page.locator("#caseTitle")).to_have_text(title(3))

        # Format lays the query out, and Undo takes it back
        page.fill("#sql", "select name from t where a>1 and b<2")
        page.click("#formatBtn")
        expect(page.locator("#sql")).to_have_value("SELECT name\nFROM t\nWHERE a > 1\n  AND b < 2")
        page.focus("#sql")
        page.keyboard.press("Control+z")
        expect(page.locator("#sql")).to_have_value("select name from t where a>1 and b<2")

        # the SQL pane puts an example in the editor
        page.click("#sideTabs button[data-side=guide]")
        page.fill("#sql", "")
        page.click("#guideSide .guide-item >> nth=0")
        expect(page.locator("#sql")).to_have_value(re.compile(r"^SELECT .+ FROM t WHERE"))

        # after joining, the access code can be put away
        page.fill("#aliasInput", "Wide")
        page.click("#joinBtn")
        expect(page.locator("#tokenBox")).to_be_visible()
        page.click("#hideTokenBtn")
        expect(page.locator("#tokenBox")).to_be_hidden()
        expect(page.locator("#showTokenBtn")).to_be_visible()

        # Next goes to the next unsolved challenge after this one: solve 1, then 3 (2 stays open)
        page.click("#sideTabs button[data-side=levels]")
        page.click(".chip[data-i='0']")
        page.fill("#sql", answer(1))
        page.click("#submitBtn")
        page.click("#nextBtn")
        expect(page.locator("#caseTitle")).to_have_text(title(2))
        page.click(".chip[data-i='2']")
        page.fill("#sql", answer(3))
        page.click("#submitBtn")
        page.click("#nextBtn")
        expect(page.locator("#caseTitle")).to_have_text(title(4))
        expect(page).to_have_url(SITE + "challenges/4/")

        # Alt+↓ / Alt+↑ change challenge, even from the editor
        page.focus("#sql")
        page.keyboard.press("Alt+ArrowDown")
        expect(page.locator("#caseTitle")).to_have_text(title(5))
        page.keyboard.press("Alt+ArrowUp")
        expect(page.locator("#caseTitle")).to_have_text(title(4))

        # badges: challenge 1 and 3 went in on the first try
        expect(page.locator("#meBadges")).to_contain_text("First try ×2")

        # a wrong answer with every row twice gets its repeated rows marked
        page.click(".chip[data-i='0']")
        once = answer(1).strip().rstrip(";")
        page.fill("#sql", f"SELECT * FROM ({once}) UNION ALL SELECT * FROM ({once})")
        page.click("#submitBtn")
        expect(page.locator("#verdict .mark-note")).to_be_visible()
        assert page.locator("#resultsTable tr.off").count() > 0

        # past submissions to this challenge come back with one click
        expect(page.locator("#historySummary")).to_have_text("Your submissions here (2)")
        page.click("#historySummary")
        page.click("#historyList [data-use='1']")
        expect(page.locator("#sql")).to_have_value(answer(1).strip())

        # the share card is drawn in the page, logo included, from a challenge's address
        assert "/challenges/" in page.url, page.url
        page.click("#shareBtn")
        expect(page.locator("#shareBox")).to_be_visible()
        page.wait_for_function("document.getElementById('shareImg').naturalWidth === 1200")
        page.click("#shareCloseBtn")
        expect(page.locator("#shareBtn")).to_be_focused()
        if shots:
            page.screenshot(path=str(shots / "e2e-wide.png"), full_page=True)

        assert not errors, errors
        assert not missing, f"not found: {missing}"
        browser.close()



def run_head_and_motion():
    """What search engines read (title, canonical, description per language) and the snow and lights toggle."""
    canonical = "link[rel=canonical]"
    with sync_playwright() as p:
        browser = getattr(p, BROWSER).launch()
        errors = []

        # the page a visit lands on keeps the site's address and title; moving to another challenge names it
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(SITE)
        expect(page.locator("#caseTitle")).to_have_text(title(1))
        expect(page).to_have_title("Frostvale SQL: 15 free Christmas SQL challenges")
        expect(page).to_have_url(SITE)
        expect(page.locator(canonical)).to_have_attribute("href", "https://frostvale.erickdonado.com/")
        page.click(".chip[data-i='1']")
        expect(page).to_have_title(f"{title(2)} – Frostvale SQL")
        expect(page).to_have_url(SITE + "challenges/2/")

        # Spanish lives under /es/, with its own canonical URL, title and description;
        # the remembered challenge is a landing too (for a visitor who chose Spanish before)
        page.evaluate("localStorage.setItem('frostvale-lang', '\"es\"')")
        page.goto(SITE + "es/")
        expect(page.locator("#caseTitle")).to_have_text(title(2, "es"))
        expect(page).to_have_title("Frostvale SQL: 15 retos de SQL navideños y gratis")
        expect(page).to_have_url(SITE + "es/")
        expect(page.locator(canonical)).to_have_attribute("href", "https://frostvale.erickdonado.com/es/")
        assert page.locator("meta[name=description]").get_attribute("content").startswith("Un reto de SQL")
        # switching language moves the address to its twin
        page.goto(SITE + "leaderboard/")
        expect(page).to_have_url(SITE + "es/leaderboard/")
        page.click("button[data-lang=en]")
        expect(page).to_have_url(SITE + "leaderboard/")
        page.click("button[data-lang=es]")
        expect(page).to_have_url(SITE + "es/leaderboard/")
        # the choice is remembered: the English address of a later visit moves to its Spanish twin
        page.goto(SITE + "groups/")
        expect(page).to_have_url(SITE + "es/groups/")
        expect(page.locator("#tab-leaderboard")).to_have_text("Clasificación")
        page.click("button[data-lang=en]")
        page.goto(SITE + "es/")
        expect(page).to_have_url(SITE)
        page.close()

        # a first visit follows the browser: its first language that is Spanish or English, else English
        for locale, start, lands in (("es-MX", "", "es/"), ("fr-FR", "es/", ""), ("en-US", "es/", "")):
            page = browser.new_page(viewport={"width": 1280, "height": 900}, locale=locale)
            page.goto(SITE + start)
            expect(page).to_have_url(SITE + lands)
            page.close()
        # the plain-HTML About page follows the browser too
        page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="es-ES")
        page.goto(SITE + "about/")
        expect(page).to_have_url(SITE + "es/about/")
        expect(page.locator("h1")).to_have_text("Acerca de Frostvale SQL")
        page.close()
        # crawlers keep the address they asked for (here Search Console's live test, which has no "bot" in its name)
        page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="en-US", user_agent="Mozilla/5.0 (Linux; Android 6.0.1) Chrome/130.0.0.0 Mobile Safari/537.36 (compatible; Google-InspectionTool/1.0;)")
        page.goto(SITE + "es/")
        expect(page.locator("#tab-leaderboard")).to_have_text("Clasificación")
        expect(page).to_have_url(SITE + "es/")
        page.close()

        # the About page is plain HTML in each language, linked from the footer
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(SITE)
        page.click("#aboutLink")
        expect(page).to_have_url(SITE + "about/")
        expect(page.locator("h1")).to_have_text("About Frostvale SQL")
        page.click(".lang-switch a[lang=es]")
        expect(page).to_have_url(SITE + "es/about/")
        expect(page.locator("h1")).to_have_text("Acerca de Frostvale SQL")
        page.click(".back")
        expect(page).to_have_url(SITE + "es/")
        page.close()

        # without scripts (as most AI crawlers read it), /es/ is already in Spanish
        context = browser.new_context(java_script_enabled=False)
        page = context.new_page()
        page.goto(SITE + "es/challenges/3/")
        expect(page.locator(".join-row h2")).to_have_text("Únete a la temporada")
        expect(page.locator("#tab-leaderboard")).to_have_text("Clasificación")
        context.close()

        # switching tab while the server is still waking up is a move too
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        held = []
        page.route("**/api/seasons", lambda route: held.append(route))
        page.goto(SITE)
        page.click("#tab-leaderboard")
        expect(page).to_have_title("Leaderboard – Frostvale SQL")
        for route in held:
            route.continue_()
        page.close()

        # pausing stops the snow and the lights, says how to resume, and is remembered
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(SITE)
        button, root = page.locator("#motionBtn"), page.locator("html")
        expect(button).to_have_attribute("aria-label", "Pause snow and lights")
        button.click()
        expect(root).to_have_class("still")
        expect(button).to_have_attribute("aria-label", "Play snow and lights")
        assert page.evaluate("getComputedStyle(document.querySelector('header'), '::after').animationPlayState") == "paused"
        page.reload()
        expect(root).to_have_class("still")
        page.click("button[data-lang=es]")
        expect(button).to_have_attribute("aria-label", "Reanudar la nieve y las luces")
        button.click()
        expect(root).not_to_have_class("still")
        page.close()

        # with reduced motion nothing moves, so there's nothing to pause
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        page = context.new_page()
        page.goto(SITE)
        expect(page.locator("#caseTitle")).to_have_text(title(1))
        expect(page.locator("#motionBtn")).to_be_hidden()
        for layer in ("::before", "::after"):
            name = page.evaluate(f"getComputedStyle(document.querySelector('header'), '{layer}').animationName")
            assert name == "none", f"header{layer} still animates with reduced motion: {name}"
        assert page.evaluate("getComputedStyle(document.querySelector('.lights b')).animationName") == "none"
        context.close()

        # offline, the service worker still opens the About pages, and any view of the app from its shell
        # (Chromium only: Playwright doesn't run service workers in Firefox or WebKit)
        if BROWSER == "chromium":
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(SITE)
            expect(page.locator("#caseTitle")).to_have_text(title(1))
            page.evaluate("navigator.serviceWorker.ready.then(() => true)")
            page.wait_for_function("!!navigator.serviceWorker.controller")
            # drop the copy of the app page the visit to / kept: a visit to any other view of the app keeps it again
            page.evaluate("caches.keys().then(ks => Promise.all(ks.map(k => caches.open(k).then(c => c.delete('/')))))")
            page.evaluate("localStorage.setItem('frostvale-lang', '\"es\"')")  # a visitor who reads it in Spanish
            page.goto(SITE + "es/challenges/3/")
            expect(page.locator("#caseTitle")).to_have_text(title(3, "es"))
            for _ in range(50):
                if page.evaluate("caches.match('/').then(r => !!r)"):
                    break
                page.wait_for_timeout(100)
            else:
                raise AssertionError("a visit to /es/challenges/3/ didn't keep a copy of the app page for offline use")
            context.set_offline(True)
            reader = lambda lang: page.evaluate(f"localStorage.setItem('frostvale-lang', '\"{lang}\"')")  # the visitor's language
            for path, heading, lang in (("about/", "About Frostvale SQL", "en"), ("es/about/", "Acerca de Frostvale SQL", "es")):
                reader(lang)
                page.goto(SITE + path)
                expect(page.locator("h1")).to_have_text(heading)
            page.goto(SITE + "es/challenges/3/")
            expect(page.locator("#tab-leaderboard")).to_have_text("Clasificación")
            reader("en")
            page.goto(SITE + "leaderboard/")
            expect(page.locator("#tab-leaderboard")).to_have_text("Leaderboard")
            expect(page.locator("#panel-leaderboard")).to_be_visible()
            context.close()

        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    shots = Path(os.environ["E2E_SHOTS"]) if os.environ.get("E2E_SHOTS") else None
    if "--no-servers" in sys.argv:
        run(shots)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            procs = start_servers(Path(tmp))
            try:
                run(shots)
            finally:
                for proc in procs:
                    proc.terminate()
