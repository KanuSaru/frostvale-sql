# Frostvale SQL

[![tests](https://github.com/KanuSaru/frostvale-sql/actions/workflows/tests.yml/badge.svg)](https://github.com/KanuSaru/frostvale-sql/actions/workflows/tests.yml)

**English** · [Español](README.es.md)

**[Play at frostvale.erickdonado.com](https://frostvale.erickdonado.com/)** (the server sleeps when nobody is playing, so the first visit can take up to a minute)

A Christmas SQL challenge: 15 challenges set in Santa's workshop (elves, toys, gift orders, reindeer and sleigh routes), from a basic `SELECT` to `WITH RECURSIVE`, with a live leaderboard, teams and classes. It runs every year from **December 1 at 00:00 to January 1 at 00:00, Colombia time (UTC−5)**. It works fully in English and Spanish, database included.

- Static frontend in `docs/` (GitHub Pages): a SQL editor with highlighting and autocomplete, a diagram of the database, and [sql.js](https://sql.js.org) (a copy served from `docs/vendor/`, with jsDelivr as fallback) in a background worker to try queries in the browser (a query that runs past 3 seconds is stopped instead of freezing the page).
- FastAPI backend in `backend/` (Render, with Postgres on Neon): grades every submission on the server and stores players, teams, classes and scores in SQLite or Postgres.

## How it works

| Level | Challenges | Points each | With hint 2 |
|---|---|---|---|
| Basic | 1–3 | 100 | 75 |
| Intermediate | 4–9 | 200 | 150 |
| Advanced | 10–13 | 300 | 225 |
| Expert | 14–15 | 500 | 375 |

- **Scoring.** Each challenge scores once. Failed attempts don't take points away. Ties go to whoever reached that score first.
- **Hints.** The first hint is free. The second is more specific and takes 25% off that challenge (set per season with `hint_penalty`).
- **Hidden check.** Every answer runs on the data players see and on a second, hidden dataset with the same tables. A query only counts if it's right on both, so typing the result in by hand fails.
- **Feedback.** Wrong answers say what's off without giving the answer away: missing rows, extra rows, duplicates, columns in the wrong order, rows that differ, or the order. The page also marks the repeated rows, the first row out of place or the extra columns in the player's own result.
- **After solving.** The player sees an explanation of the concept and a reference solution.
- **Teams.** Up to four players (`TEAM_MAX_SIZE`) share one code. A team scores each challenge once, from the moment a member solves it while on the team.
- **Links to a challenge.** `/challenges/7/` opens challenge 7 (and `/es/challenges/7/` in Spanish), so you can share a link straight to it; `/leaderboard/` and `/groups/` open those tabs. Older `#challenges/7` links still work. Alt+↑ and Alt+↓ (⌥ on a Mac) move between challenges.
- **Classes.** Anyone can create a class, for a course, a club or a group of friends, and share its code. Members get a class leaderboard; whoever created it also gets a grid of who solved or got stuck on each challenge, and who used hint 2. It works during a season and afterwards, for practice.
- **Warm-up.** A first-time player gets three steps with Try (run a query, see an error, count rows) before challenge 1. No points; it can be skipped.
- **Editor helpers.** Format (Shift+Alt+F) lays a query out by clause, and each challenge keeps your last 10 submissions in the browser, ready to load again.
- **Installable, and Try works offline.** The site is a PWA. Without a connection it opens the season from the last visit, so Try still runs, and the About page opens too; submitting and the leaderboard need the server.
- **SQL quick reference.** Beside the editor: examples from `WHERE` to window functions and `WITH RECURSIVE`, which go into the editor with a click.
- **Share card.** Players can download or share an image with their alias, challenges solved, points, rank and badges. After the season it becomes a recap with the final place and the hardest challenge they solved.
- **Competition.** Badges (first to solve, first try, a level complete, all challenges, no second hints), a live leaderboard that marks who moved up, solve rates per challenge, progress by level, and final standings with podium and season stats.
- **After the season.** Each season stays online as practice: solutions, paid hints and explanations become public, and answers are graded but don't score.
- No email or password: each player gets an access code when they sign up.

### Languages

- The interface, statements, hints, explanations and server messages exist in English (default) and Spanish. The project name stays in English in both.
- **Each language has its own database.** Same rows and the same answers, translated: English players query `elves`, `toys` and `'Frozen Lake'`; Spanish players query `duendes`, `juguetes` and `'Lago Helado'`. A submission says which language it was written for and is graded against that language's answer.
- The Spanish site lives under `/es/`, like erickdonado.com. A visitor is taken to their language: the one they picked before, else their browser's first of Spanish and English, else English; crawlers keep the address. Server messages follow `?lang=` or `Accept-Language`, and fall back to English.

## Every December

Each Christmas is its own season, with its own challenges and its own leaderboard:

| Season folder | Opens | Closes |
|---|---|---|
| `christmas-2026` | 2026-12-01 00:00 (UTC−5) | 2027-01-01 00:00 (UTC−5) |
| `christmas-2027` | 2027-12-01 00:00 (UTC−5) | 2028-01-01 00:00 (UTC−5) |

- **Before December 1** the site shows the upcoming season with a countdown. Players can sign up, read the statements and try queries, but submissions open at the start.
- **During December** submissions score and the leaderboard is live.
- **From January 1** the season closes: the final standings stay up, and its solutions, paid hints and explanations are published. It becomes practice: answers are still graded, but they don't score.
- **Next year** add a new folder with new challenges (see below). Its leaderboard starts empty, and past years stay in the season picker as practice.

## Seasons

Each season is a folder in `backend/seasons/<id>/`:

```
season.json        names, dates (with UTC offset), levels, hint_penalty and the 15 public statements
schema.en.sql      CREATE TABLE statements          schema.es.sql
data.en.sql        the rows players can see          data.es.sql
```

Its **answer key** is private and never goes in the repo: `backend/private/<id>.json` (git-ignored) locally, or the `SEASON_SECRETS` variable in production. It holds:

```json
{
  "solutions":    {"en": {"1": "SELECT ..."}, "es": {...}},
  "hidden_data":  {"en": "INSERT INTO ...", "es": "INSERT INTO ..."},
  "hints":        {"en": {"1": "the paid hint"}, "es": {...}},
  "explanations": {"en": {"1": "why it works"}, "es": {...}},
  "checks":       [{"lang": "en", "challenge": 11, "sql": "another correct query", "expect": "correct"}]
}
```

`checks` is optional: extra queries the tests grade, such as other correct solutions or wrong answers with the feedback they should get (`order`, `missing_rows`, `hidden_mismatch`…). Keep them here and not in the tests, so no answer ends up in the repo.

To run a new season, add a folder with new challenges and its answer key, then run the tests. They check that every text is translated, that both languages have the same rows, that every reference answer returns rows and differs between the visible and hidden data, and that no expected order depends on ties. Then run `python tools/pages/make_pages.py`, which rewrites the season's dates, levels and topics in the pages, the About pages, `docs/llms.txt` and the structured data (`test_pages.py` fails until you do), and refresh `SEASON_SECRETS`. The site opens the active season, or the next one, or the most recent; a picker appears once there's more than one.

Keep the names, places and ids that a statement mentions (here Grand Elf Bartholomew, Vixen, the North Pole and the Frozen Lake) the same in the hidden data, so a query that looks them up stays correct.

## Layout

```
backend/
  app/
    seasons.py   loads season folders and answer keys
    judge.py     runs queries in isolated SQLite, on visible and hidden data
    service.py   the game rules: scoring, hints, teams, classes, stats
    store.py     storage, the same SQL on SQLite and Postgres
    db.py        the SQLite / Postgres adapter
    main.py      FastAPI routes (thin wrappers over service.py)
    i18n.py      server messages in English and Spanish
    config.py    environment variables
  seasons/       one folder per season (public)
  private/       answer keys (git-ignored)
  tests/         test_core.py (standard library), test_api.py and test_pages.py (pytest)
  pack_secrets.py
docs/            the site: index.html, styles.css, config.js, js/ (app, editor, diagram, sql runner, i18n),
                 one generated copy of index.html per address (es/, challenges/N/, leaderboard/, groups/),
                 about/ and es/about/ (plain pages about the game),
                 vendor/sql.js, fonts/, the icons and og.png (the link preview)
                 manifest.webmanifest and sw.js (installable, Try works offline)
                 robots.txt, sitemap.xml and llms.txt (for search engines and AI assistants)
e2e/             browser test against the real API
tools/og/        the link-preview generator (python tools/og/make_og.py)
tools/pages/     writes the pages above, llms.txt, the sitemap and the structured data from index.html,
                 i18n.js and the season: rerun it after changing any of them (python tools/pages/make_pages.py)
tools/icons/     the app icons (python tools/icons/make_icons.py)
```

## Run locally

```bash
cd backend
mkdir -p private && cp /path/to/christmas-2026.json private/   # the answer key
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m unittest tests.test_core   # game rules
pytest                               # HTTP routes
uvicorn app.main:app --reload
```

In another terminal:

```bash
cd docs && python -m http.server 5500
```

Open http://localhost:5500 (Spanish at http://localhost:5500/es/, once Spanish is picked or with a browser in Spanish). On `localhost` the site talks to `http://127.0.0.1:8000` automatically. For the browser test: `pip install playwright && python -m playwright install chromium && python e2e/test_site.py`. The accessibility check runs the same way: `python e2e/test_a11y.py`.

## Deploy

### 1. Backend on Render, database on Neon

Both have free plans. Render's free server sleeps after 15 minutes without visits, and the first request then takes about a minute while it wakes (the page says so). Its disk is wiped on every restart, so scores live in Postgres on Neon.

1. **Neon:** create a project (pick **AWS US East 1**, next to Render's Virginia region) and copy its connection string, `postgresql://...?sslmode=require`. Tables are created on startup.
2. **Render:** **New → Blueprint**, pick this repo. [`render.yaml`](render.yaml) sets up the service from `backend/Dockerfile`, with its health check, region and `ALLOWED_ORIGINS`, and generates `ADMIN_TOKEN`. It asks for two values:

   | Variable | Value |
   |---|---|
   | `SEASON_SECRETS` | the output of `cd backend && python pack_secrets.py` (every answer key, compressed into one line) |
   | `DATABASE_URL` | the Neon connection string |

   Optional, on the service's **Environment** tab: `TEAM_MAX_SIZE` (default `4`), and the limits `SUBMITS_PER_MINUTE`, `REGISTRATIONS_PER_HOUR`, `GROUP_ACTIONS_PER_HOUR` (default 15, 5 and 20).

   `TRUSTED_PROXY_HOPS` (default `1`) is how many proxies in front of the server append to `X-Forwarded-For`; it should match that number (Render: 1). The per-IP limits use the entry the outermost of them added, counted from the right, because anything to its left is whatever the client sent. `0` ignores the header and uses the connecting address (for a server with no proxy in front).
3. Check `https://frostvale-sql.onrender.com/api/health`. Pushes to `main` that touch `backend/` redeploy it.

Rate limits are stored in the database, so they hold across restarts. Any host that runs a Dockerfile works the same way: without `DATABASE_URL` the server uses SQLite at `DB_PATH`, which needs a persistent disk. The container runs as an unprivileged user (uid 10001), so mount that disk at `/srv` (the default `DB_PATH` is `/srv/frostvale.db`) or make its folder writable by that uid.

### 2. Frontend on GitHub Pages

1. Put the Render URL in `docs/config.js`.
2. On GitHub: **Settings → Pages → Deploy from a branch**, branch `main`, folder `/docs`.
3. Serve it from a domain of its own: its addresses and files start at `/` (`/challenges/3/`, `/es/`, `/styles.css`), so it doesn't work under `https://<user>.github.io/frostvale-sql/`. Add a `CNAME` record pointing to `<user>.github.io`, set the domain under **Settings → Pages → Custom domain** (it's saved in `docs/CNAME`), and add it to `ALLOWED_ORIGINS` on Render. This one is at `https://frostvale.erickdonado.com`.

### 3. Continuous integration

Add the `SEASON_SECRETS` secret under **Settings → Secrets and variables → Actions**. Every push then runs the game rules on SQLite and on Postgres, the FastAPI tests, and a browser test of the real page against the real API, plus an axe-core accessibility check of its main states (`e2e/test_a11y.py`, WCAG 2.1 AA, fails on serious or critical issues). A Lighthouse job, which needs no secret, holds the page to the scores in `lighthouserc.json`: performance and best practices 90+, accessibility and SEO 95+.

### 4. Keeping the API awake in December

[`keep-warm.yml`](.github/workflows/keep-warm.yml) pings `/api/health` every 5 minutes from 07:00 to 23:00 Colombia time during the season (Dec 1 to Jan 1), so daytime players don't wait for the server to wake. It doesn't run around the clock because Render's 750 free hours a month are shared by every free service in the workspace, and using them up suspends all of them until the next month: this window takes about 500 hours and leaves the rest for the other services. To change the hours, edit its `cron` lines (they're in UTC); to stop it, disable the workflow in the **Actions** tab. The optional `API_URL` repository variable points it at another server. GitHub disables scheduled workflows in a public repo after 60 days without activity, so before December check that it's still enabled in the **Actions** tab.

### 5. Nightly backups in December

[`backup.yml`](.github/workflows/backup.yml) dumps the database every night of the season at 03:17 Colombia time, from Dec 1 to Jan 7 (the first week of January keeps the final standings). It needs two secrets under **Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `DATABASE_URL` | the Neon connection string (the direct one, without `-pooler` in the host, is the one Neon recommends for `pg_dump`) |
| `BACKUP_PASSPHRASE` | a long random passphrase (`openssl rand -base64 32`); keep a copy outside GitHub, because without it the backups can't be read |

Without either one the run is skipped with a notice. It installs `pg_dump` 17 from the PostgreSQL apt repository (a newer one if Neon's server is newer), makes a `--format=custom --no-owner --no-privileges` dump, encrypts it with GPG (AES-256) and checks that it decrypts, then uploads it as the artifact `db-YYYY-MM-DD`, kept for 30 days. It's encrypted because this repo is public: anyone signed in to GitHub can download a public repo's workflow artifacts, and the dump has player aliases, schools and token hashes. To make one outside the schedule, run it from the **Actions** tab (**Run workflow**).

To restore, download and decrypt it, then load it into a [Neon branch](https://neon.com/docs/introduction/branching) first, check it there, and only then into the main one:

```bash
gh run list --workflow backup.yml                 # find the run
gh run download <run-id> -n db-2026-12-24         # gets frostvale.dump.gpg
gpg -d -o frostvale.dump frostvale.dump.gpg       # asks for BACKUP_PASSPHRASE
pg_restore --clean --if-exists --no-owner -d "$BRANCH_DATABASE_URL" frostvale.dump
```

`--clean` drops the tables before recreating them, so whatever the target database holds is replaced.

## Moderation

To suspend a player (they disappear from leaderboards and stats and can't play):

```bash
curl -X POST https://YOUR-DOMAIN/api/admin/players/ALIAS/ban \
  -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"banned": true}'
```

Send `{"banned": false}` to reinstate them.

## API

Routes marked 🔑 need `Authorization: Bearer <access code>`; (🔑) means optional. `{sid}` is a season id.

| Method | Route | What it does |
|---|---|---|
| GET | `/api/health` | Service status |
| GET | `/api/seasons` | Every season with its state, and which one is current |
| GET | `/api/seasons/{sid}` | Both databases with table metadata, statements, free hints, stats; after the season, also solutions, paid hints, explanations and a summary |
| GET | `/api/seasons/{sid}/stats` | Solvers, attempters and the first solver of each challenge |
| GET | `/api/seasons/{sid}/leaderboard?kind=players\|teams` | Top 100 |
| GET | `/api/seasons/{sid}/me` 🔑 | Points, rank, solved challenges, hints used, progress by level, badges, team and classes |
| POST | `/api/seasons/{sid}/submit` 🔑 | Grades `{challenge_id, sql, lang}` |
| POST | `/api/seasons/{sid}/hints` (🔑) | The paid hint for `{challenge_id, lang}` |
| GET | `/api/seasons/{sid}/challenges/{id}/review` (🔑) | Explanation and reference solution, once solved or after the season |
| GET | `/api/seasons/{sid}/classes/{id}` 🔑 | Class leaderboard; its creator also gets the progress grid |
| POST | `/api/players` | Registers `{alias, school}` and returns the access code |
| POST | `/api/teams` 🔑 · `/api/teams/join` 🔑 · `/api/teams/leave` 🔑 | Create with `{name}`, join with `{code}`, leave |
| POST | `/api/classes` 🔑 · `/api/classes/join` 🔑 · `/api/classes/{id}/leave` 🔑 | Create with `{name}`, join with `{code}`, leave |

Errors come back as `{"detail": "message in the player's language", "code": "machine_code"}`. Interactive docs are at the backend's `/docs`.

## License

MIT
