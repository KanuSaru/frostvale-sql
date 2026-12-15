"""Tests for seasons, the judge, the store and every game rule. Standard library only.

    cd backend && python -m unittest tests.test_core

They need the private answer key (backend/private/<season>.json or SEASON_SECRETS).
Set TEST_DATABASE_URL=postgresql://... to run the store and game tests on Postgres too.
"""
import json
import os
import sqlite3
from contextlib import closing
import string
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.db import SqliteDatabase  # noqa: E402
from app.i18n import LANGS, MESSAGES, pick_lang, t  # noqa: E402
from app.judge import Judge, QueryError, QueryResult, compare  # noqa: E402
from app.seasons import load_seasons, pack_secrets  # noqa: E402
from app.service import ApiError, Game  # noqa: E402
from app.store import Store  # noqa: E402

SETTINGS = Settings()
DAY = 86_400_000


def _have_keys() -> bool:
    if SETTINGS.season_secrets:
        return True
    seasons = [p.name for p in Path(SETTINGS.seasons_dir).iterdir() if (p / "season.json").exists()]
    return all((Path(SETTINGS.secrets_dir) / f"{s}.json").exists() for s in seasons)


HAVE_KEYS = _have_keys()
SEASONS = load_seasons(SETTINGS.seasons_dir, SETTINGS.secrets_dir, SETTINGS.season_secrets) if HAVE_KEYS else {}
SEASON = next(iter(SEASONS.values()), None)
JUDGES = {sid: Judge(s) for sid, s in SEASONS.items()}  # built once: they're read-only
needs_keys = unittest.skipUnless(HAVE_KEYS, "private answer keys not found")


def typed_in(judge, cid, lang):
    """The visible answer typed in as literal values: right on the visible data, wrong on the hidden data."""
    def lit(v):
        if v is None:
            return "NULL"
        if isinstance(v, (int, float)):
            return repr(v)
        return "'" + str(v).replace("'", "''") + "'"
    rows = judge.expected[(lang, "visible", cid)].rows
    return " UNION ALL ".join("SELECT " + ", ".join(lit(v) for v in row) for row in rows)


def biggest_table(lang):
    return max(SEASON.tables[lang], key=lambda tb: tb["rows"])


def make_database():
    """A fresh, empty database: SQLite in memory, or Postgres when TEST_DATABASE_URL is set."""
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        return SqliteDatabase(":memory:")
    from app.db import PostgresDatabase

    db = PostgresDatabase(url, max_size=2)
    db.executescript("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    return db


# ---------------------------------------------------------------------------
@needs_keys
class SeasonContentTests(unittest.TestCase):
    def test_every_challenge_is_translated(self):
        for s in SEASONS.values():
            for c in s.challenges:
                for key in ("title", "prompt", "hint", "columns", "concepts"):
                    with self.subTest(season=s.id, challenge=c["id"], field=key):
                        self.assertEqual(set(c[key]), set(LANGS))
                        self.assertTrue(all(c[key][lang] for lang in LANGS))
                for part in (s.solutions, s.hints, s.explanations):
                    self.assertTrue(all(part[lang][c["id"]].strip() for lang in LANGS))
                self.assertEqual(len(c["columns"]["en"].split(",")), len(c["columns"]["es"].split(",")))

    def test_datasets_have_the_same_tables_and_rows_in_every_language(self):
        for s in SEASONS.values():
            for which in ("visible_sql", "hidden_sql"):
                counts = {}
                for lang in LANGS:
                    with closing(sqlite3.connect(":memory:")) as conn:
                        conn.executescript(getattr(s, which)(lang))
                        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY rowid")]
                        counts[lang] = [conn.execute(f'SELECT COUNT(*) FROM "{tb}"').fetchone()[0] for tb in tables]
                with self.subTest(season=s.id, dataset=which):
                    self.assertEqual(counts["en"], counts["es"])

    def test_reference_answers_differ_between_datasets_and_never_depend_on_ties(self):
        """A hardcoded answer must fail the hidden check, and a valid ORDER BY must give one order."""
        for s in SEASONS.values():
            for lang in LANGS:
                for c in s.challenges:
                    sql = s.solutions[lang][c["id"]]
                    results = {}
                    for which in ("visible_sql", "hidden_sql"):
                        for reverse in (False, True):
                            with closing(sqlite3.connect(":memory:")) as conn:
                                conn.executescript(getattr(s, which)(lang))
                                if reverse:  # flips the order of rows the query leaves unordered
                                    conn.execute("PRAGMA reverse_unordered_selects = ON")
                                results[(which, reverse)] = conn.execute(sql).fetchall()
                    with self.subTest(season=s.id, lang=lang, challenge=c["id"]):
                        vis, hid = results[("visible_sql", False)], results[("hidden_sql", False)]
                        self.assertTrue(vis and hid)
                        self.assertNotEqual(sorted(map(repr, vis)), sorted(map(repr, hid)))
                        if c["ordered"]:
                            self.assertEqual(vis, results[("visible_sql", True)])
                            self.assertEqual(hid, results[("hidden_sql", True)])

    def test_secrets_can_come_from_one_environment_variable(self):
        packed = pack_secrets(SETTINGS.secrets_dir) if not SETTINGS.season_secrets else SETTINGS.season_secrets
        with tempfile.TemporaryDirectory() as empty:
            loaded = load_seasons(SETTINGS.seasons_dir, empty, packed)
        self.assertEqual(set(loaded), set(SEASONS))

    def test_incomplete_answer_key_is_rejected(self):
        folder = Path(SETTINGS.seasons_dir) / SEASON.id
        key = {"solutions": {lang: {str(k): v for k, v in SEASON.solutions[lang].items()} for lang in LANGS},
               "hidden_data": SEASON.hidden_data, "hints": {"en": {}, "es": {}}, "explanations": {"en": {}, "es": {}}}
        with self.assertRaises(RuntimeError) as ctx:
            load_seasons(str(folder.parent), "/nonexistent", json.dumps({SEASON.id: key}))
        self.assertIn("hints.en", str(ctx.exception))

    def test_schema_metadata_lists_foreign_keys(self):
        tables = {tb["name"]: tb for tb in SEASON.tables["en"]}
        refs = {c["name"]: c["ref"] for c in tables["elves"]["columns"]}
        self.assertEqual(refs["workshop_id"], {"table": "workshops", "column": "id"})
        self.assertEqual(refs["mentor_id"], {"table": "elves", "column": "id"})


class MessageTests(unittest.TestCase):
    def test_every_message_has_every_language_with_the_same_placeholders(self):
        fmt = string.Formatter()
        for code, entry in MESSAGES.items():
            with self.subTest(code=code):
                self.assertEqual(set(entry), set(LANGS))
                fields = {lang: {f for _, f, _, _ in fmt.parse(entry[lang]) if f} for lang in LANGS}
                self.assertEqual(fields["en"], fields["es"])

    def test_pick_lang(self):
        self.assertEqual(pick_lang(None, None), "en")
        self.assertEqual(pick_lang(None, "es-CO,es;q=0.9"), "es")
        self.assertEqual(pick_lang("en", "es"), "en")
        self.assertEqual(pick_lang(None, "fr-FR"), "en")
        self.assertEqual(t("row_count", "es", got=1, expected=2), "Tu consulta devuelve 1 fila(s); la respuesta tiene 2.")


# ---------------------------------------------------------------------------
@needs_keys
class JudgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.judge = JUDGES[SEASON.id]

    def grade(self, cid, sql, lang="en"):
        return self.judge.grade(cid, sql, lang).verdict

    def test_reference_solutions_pass(self):
        for lang in LANGS:
            for c in SEASON.challenges:
                with self.subTest(lang=lang, challenge=c["id"]):
                    self.assertTrue(self.grade(c["id"], SEASON.solutions[lang][c["id"]], lang).correct)

    def test_typed_in_answers_fail_the_hidden_check(self):
        """Every visible answer, typed in as literal values, must be rejected."""
        for s in SEASONS.values():
            judge = JUDGES[s.id]
            for lang in LANGS:
                for c in s.challenges:
                    with self.subTest(season=s.id, lang=lang, challenge=c["id"]):
                        sql = typed_in(judge, c["id"], lang)
                        self.assertEqual(judge.grade(c["id"], sql, lang).verdict.code, "hidden_mismatch")

    def test_answer_key_checks(self):
        """Extra queries kept in the private answer key: other correct solutions,
        and wrong ones with the feedback they must get."""
        for s in SEASONS.values():
            for i, chk in enumerate(s.checks):
                with self.subTest(season=s.id, check=i, expect=chk["expect"]):
                    verdict = JUDGES[s.id].grade(chk["challenge"], chk["sql"], chk["lang"]).verdict
                    self.assertEqual(verdict.code, chk["expect"])

    def test_feedback_details_point_at_the_players_own_result(self):
        """The counts and the first misplaced row go to the page; nothing from the expected rows does."""
        ch = {"ordered": True, "columns": {"en": "name, age", "es": "nombre, edad"}}
        exp = QueryResult(["name", "age"], [["a", 3], ["b", 2], ["c", 1]])
        order = compare(ch, QueryResult(["name", "age"], [["a", 3], ["c", 1], ["b", 2]]), exp, "en")
        self.assertEqual((order.code, order.params), ("order", {"first_off": 1}))
        dup = compare(ch, QueryResult(["name", "age"], [["a", 3], ["b", 2], ["b", 2], ["c", 1]]), exp, "en")
        self.assertEqual((dup.code, dup.params), ("duplicate_rows", {"got": 4, "expected": 3}))
        for v in (order, dup):
            self.assertNotIn("rows", v.params)

    def test_column_order_only_for_whole_columns_swapped(self):
        """Swapped columns name both orders; values swapped inside some rows are wrong rows, not column order."""
        ch = {"ordered": True, "columns": {"en": "city, hops", "es": "ciudad, saltos"}}
        exp = QueryResult(["city", "hops"], [["a", 1], ["b", 2]])
        swapped = compare(ch, QueryResult(["hops", "city"], [[1, "a"], [2, "b"]]), exp, "en")
        self.assertEqual((swapped.code, swapped.params), ("column_order", {"columns": "city, hops", "got": "hops, city"}))
        ch = {"ordered": True, "columns": {"en": "x, y", "es": "x, y"}}
        exp = QueryResult(["x", "y"], [["a", "b"], ["c", "d"]])
        mixed = compare(ch, QueryResult(["x", "y"], [["b", "a"], ["c", "d"]]), exp, "en")
        self.assertEqual(mixed.code, "rows_differ")

    def test_errors(self):
        big = biggest_table("en")
        col = big["columns"][0]["name"]
        name = big["name"]
        cases = [
            ("ATTACH DATABASE '/tmp/x.db' AS x", "not_allowed"),
            (f"PRAGMA table_info({name})", "not_allowed"),
            ("SELECT 1; SELECT 2", "one_statement"),
            ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT count(*) FROM n", "timeout"),
            (f"SELECT * FROM {name} a, {name} b, {name} c", "too_many_rows"),
            (f"SELEC {col} FROM {name}", "sqlite"),
            ("   ", "empty"),
        ]
        for sql, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(QueryError) as ctx:
                    self.judge.grade(1, sql, "en")
                self.assertEqual(ctx.exception.code, code)
        self.assertFalse(Path("/tmp/x.db").exists())

    def test_statements_without_rows_are_not_answers(self):
        big = biggest_table("en")
        col = big["columns"][-1]["name"]
        self.assertEqual(self.grade(1, f"UPDATE {big['name']} SET {col} = {col}").code, "no_rows")

    def test_writes_never_leak_between_runs(self):
        big = biggest_table("es")
        self.judge.run(f"DELETE FROM {big['name']}", "es")
        self.assertEqual(self.judge.run(f"SELECT COUNT(*) FROM {big['name']}", "es").rows, [[big["rows"]]])

    def test_each_language_has_its_own_database(self):
        with self.assertRaises(QueryError):
            self.judge.grade(1, SEASON.solutions["es"][1], "en")


# ---------------------------------------------------------------------------
class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@needs_keys
class GameTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(SEASON.start_ms + DAY)  # the season is live
        self.settings = Settings(admin_token="secret", team_max_size=3)
        self.db = make_database()
        self.game = Game(self.settings, Store(self.db), SEASONS, self.clock, JUDGES)
        self.tokens = {}

    def tearDown(self):
        self.db.close()

    # helpers
    def join(self, alias, school="", ip=None):
        r = self.game.register(alias, school, ip or f"ip-{alias}")
        self.tokens[alias] = r["token"]
        return self.game.authenticate("Bearer " + r["token"])

    def solve(self, player, cid, lang="en"):
        return self.game.submit(player, SEASON.id, cid, SEASON.solutions[lang][cid], lang)

    def assertApiError(self, code, fn, *args):
        with self.assertRaises(ApiError) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.code, code)
        return ctx.exception

    # seasons
    def test_current_season_and_payload_while_live(self):
        self.assertEqual(self.game.seasons_list()["current"], SEASON.id)
        payload = self.game.season_payload(SEASON.id)
        self.assertEqual(payload["season"]["state"], "active")
        first = payload["challenges"][0]
        for secret in ("solution", "hint2", "explanation"):
            self.assertNotIn(secret, first)
        self.assertEqual(first["discounted"], 75)
        self.assertIn("CREATE TABLE duendes", payload["schema"]["es"]["sql"])
        self.assertNotIn("summary", payload)

    def test_closed_season_is_practice(self):
        ana = self.join("Ana")
        self.solve(ana, 1)
        self.clock.now = SEASON.end_ms + DAY
        payload = self.game.season_payload(None)
        self.assertEqual(payload["season"]["state"], "closed")
        self.assertIn("solution", payload["challenges"][0])
        self.assertEqual(payload["summary"]["players"][0]["alias"], "Ana")
        r = self.solve(ana, 2)
        self.assertTrue(r["correct"])
        self.assertFalse(r["new_solve"])
        self.assertIn("practice", r["message"])
        self.assertEqual(self.game.me(ana, None)["solved"], [1, 2])  # practice shows as solved
        self.assertEqual(self.game.me(ana, None)["points"], 100)  # but only season solves score
        self.assertEqual(self.game.unlock_hint(None, None, 3, "es")["cost"], 0)
        self.assertIn("explanation", self.game.review(None, None, 3, "en"))

    def test_upcoming_season_blocks_submissions(self):
        self.clock.now = SEASON.start_ms - DAY
        ana = self.join("Ana")
        self.assertApiError("season_pending", self.solve, ana, 1)

    def test_statements_stay_hidden_until_the_start(self):
        self.clock.now = SEASON.start_ms - DAY
        ana = self.join("Ana")
        payload = self.game.season_payload(None)
        self.assertTrue(payload["locked"])
        self.assertEqual(set(payload["challenges"][0]), {"id", "level", "points", "discounted"})
        self.assertIn("CREATE TABLE elves", payload["schema"]["en"]["sql"])  # the sandbox is open
        self.assertApiError("season_pending", self.game.unlock_hint, ana, None, 1, "en")
        self.clock.now = SEASON.start_ms + 1
        payload = self.game.season_payload(None)
        self.assertFalse(payload["locked"])
        self.assertIn("prompt", payload["challenges"][0])

    def test_unknown_season_and_challenge(self):
        ana = self.join("Ana")
        self.assertApiError("season_not_found", self.game.season_payload, "nope")
        self.assertApiError("no_challenge", self.game.submit, ana, SEASON.id, 99, "SELECT 1", "en")

    # players
    def test_register_rules(self):
        self.join("Erick")
        self.assertApiError("alias_taken", self.game.register, "erick", "", "ip-2")
        self.assertApiError("alias_invalid", self.game.register, "<script>", "", "ip-3")
        for i in range(self.settings.registrations_per_hour):
            self.game.register(f"Player{i}", "", "same-ip")
        self.assertApiError("too_many_signups", self.game.register, "OneMore", "", "same-ip")
        self.clock.now += 3_600_001
        self.game.register("OneMore", "", "same-ip")

    def test_authentication(self):
        self.assertApiError("need_auth", self.game.authenticate, "")
        self.assertApiError("bad_token", self.game.authenticate, "Bearer nope")

    # playing and scoring
    def test_scoring_first_blood_and_ranking(self):
        ana, beto = self.join("Ana"), self.join("Beto")
        r = self.solve(ana, 1)
        self.assertTrue(r["correct"] and r["new_solve"] and r["first_blood"])
        self.assertEqual(r["points"], 100)
        self.assertIn("explanation", r["review"])
        self.clock.now += 1000
        r2 = self.solve(beto, 1)
        self.assertTrue(r2["new_solve"])
        self.assertFalse(r2["first_blood"])
        self.assertFalse(self.solve(ana, 1)["new_solve"])
        board = self.game.leaderboard(None, "players")["rows"]
        self.assertEqual([(r["alias"], r["points"], r["first_bloods"]) for r in board], [("Ana", 100, 1), ("Beto", 100, 0)])
        self.clock.now += 1000
        self.solve(beto, 4, "es")
        self.assertEqual(self.game.leaderboard(None)["rows"][0]["alias"], "Beto")
        me = self.game.me(beto, None)
        self.assertEqual((me["points"], me["position"], me["solved"]), (300, 1, [1, 4]))
        self.assertEqual(me["by_level"][0], {"level": "basic", "solved": 1, "total": 3})
        stats = self.game.stats(None)
        self.assertEqual(stats["challenges"]["1"], {"solvers": 2, "attempters": 2, "first_blood": "Ana"})
        self.assertEqual(stats["totals"]["solves"], 3)

    def test_wrong_and_broken_answers_are_recorded_as_attempts(self):
        ana = self.join("Ana")
        wrong = self.game.submit(ana, None, 1, "SELECT 1", "en")
        self.assertFalse(wrong["correct"])
        self.assertEqual(wrong["code"], "column_count")
        broken = self.game.submit(ana, None, 1, "SELEC", "es")
        self.assertTrue(broken["error"])
        cheat = self.game.submit(ana, None, 13, typed_in(JUDGES[SEASON.id], 13, "en"), "en")
        self.assertEqual(cheat["code"], "hidden_mismatch")
        self.assertEqual(self.game.stats(None)["challenges"]["1"]["attempters"], 1)

    def test_submit_rate_limit(self):
        ana = self.join("Ana")
        for _ in range(self.settings.submits_per_minute):
            self.game.submit(ana, None, 1, "SELECT 1", "en")
        self.assertApiError("slow_down", self.game.submit, ana, None, 1, "SELECT 1", "en")
        self.clock.now += 60_001
        self.game.submit(ana, None, 1, "SELECT 1", "en")

    def test_paid_hint_lowers_the_points(self):
        ana = self.join("Ana")
        self.assertApiError("need_auth", self.game.unlock_hint, None, None, 10, "en")
        h = self.game.unlock_hint(ana, None, 10, "es")
        self.assertEqual(h["cost"], 75)
        self.assertEqual(h["hint"], SEASON.hints["es"][10])
        self.assertEqual(self.game.me(ana, None)["hints"], [10])
        self.assertEqual(self.solve(ana, 10)["points"], 225)
        self.assertEqual(self.game.unlock_hint(ana, None, 10, "en")["cost"], 0)  # already solved
        self.solve(ana, 1)
        self.assertEqual(self.game.unlock_hint(ana, None, 1, "en")["cost"], 0)
        self.assertEqual(self.game.me(ana, None)["points"], 325)

    def test_badges(self):
        ana, beto = self.join("Ana"), self.join("Beto")
        self.assertEqual(self.game.me(ana, None)["badges"], [])
        self.game.submit(beto, None, 2, "SELEC 1", "en")  # a broken query counts as an attempt
        for cid in (1, 2):
            self.clock.now += 1000
            self.solve(beto, cid)
        self.clock.now += 1000
        self.solve(ana, 2)
        self.assertEqual(self.game.me(beto, None)["badges"], [{"id": "first_blood", "n": 2}, {"id": "first_try", "n": 1}])
        self.assertEqual(self.game.me(ana, None)["badges"], [{"id": "first_try", "n": 1}])
        first_level = SEASON.levels[0]["id"]
        for c in SEASON.challenges:
            if c["level"] == first_level:
                self.clock.now += 61_000  # past the submit rate limit
                self.solve(ana, c["id"])
        self.assertIn({"id": "level", "level": first_level}, self.game.me(ana, None)["badges"])
        self.game.unlock_hint(ana, None, SEASON.challenges[-1]["id"], "en")
        for c in SEASON.challenges:
            self.clock.now += 61_000
            self.solve(ana, c["id"])
        ids = [b["id"] for b in self.game.me(ana, None)["badges"]]
        self.assertIn("all_clear", ids)
        self.assertNotIn("no_hints", ids)  # hint 2 was bought for one of them

    def test_review_unlocks_after_solving(self):
        ana = self.join("Ana")
        self.assertApiError("need_auth", self.game.review, None, None, 1, "en")
        self.assertApiError("review_locked", self.game.review, ana, None, 1, "en")
        self.solve(ana, 1)
        review = self.game.review(ana, None, 1, "es")
        self.assertEqual((review["solution"], review["explanation"]), (SEASON.solutions["es"][1], SEASON.explanations["es"][1]))

    def test_banned_players_disappear(self):
        ana, beto = self.join("Ana"), self.join("Beto")
        self.solve(ana, 1)
        self.solve(beto, 2)
        self.assertApiError("admin_denied", self.game.ban, "wrong", "Ana", True)
        self.game.ban("secret", "ana", True)
        self.assertEqual([r["alias"] for r in self.game.leaderboard(None)["rows"]], ["Beto"])
        self.assertIsNone(self.game.stats(None)["challenges"]["1"]["first_blood"])
        self.assertApiError("banned", self.game.authenticate, "Bearer " + self.tokens["Ana"])
        self.assertApiError("no_alias", self.game.ban, "secret", "Nobody", True)

    # teams
    def test_teams(self):
        ana, beto, caro, dani = (self.join(n) for n in ("Ana", "Beto", "Caro", "Dani"))
        self.solve(ana, 1)  # before joining a team: doesn't count for it
        team = self.game.create_team(ana, "Query  Elves")["team"]
        self.assertEqual(team["name"], "Query Elves")
        self.assertEqual(len(team["code"]), 6)
        self.assertApiError("team_name_taken", self.game.create_team, beto, "query elves")
        self.assertApiError("already_in_team", self.game.create_team, ana, "Another")
        self.assertApiError("team_code_invalid", self.game.join_team, beto, "ZZZZZZ")
        code = team["code"]
        dashed = code[:3].lower() + "-" + code[3:]
        self.assertEqual(self.game.join_team(beto, dashed)["team"]["members"], ["Ana", "Beto"])
        self.game.join_team(caro, code)
        self.assertApiError("team_full", self.game.join_team, dani, code)
        self.solve(beto, 2)
        self.clock.now += 1000
        self.solve(caro, 2)  # same challenge: the team scores it once
        self.game.unlock_hint(caro, None, 3, "en")
        self.solve(caro, 3)
        teams = self.game.leaderboard(None, "teams")["rows"]
        self.assertEqual(len(teams), 1)
        self.assertEqual((teams[0]["name"], teams[0]["points"], teams[0]["solved"], teams[0]["members"]),
                         ("Query Elves", 175, 2, 3))
        self.assertEqual(self.game.leaderboard(None)["rows"][0]["team"], "Query Elves")
        self.game.leave_team(caro)
        self.assertApiError("not_in_team", self.game.leave_team, caro)
        self.assertEqual(self.game.join_team(dani, code)["team"]["members"], ["Ana", "Beto", "Dani"])
        self.assertApiError("bad_kind", self.game.leaderboard, None, "schools")

    def test_group_actions_are_rate_limited(self):
        ana = self.join("Ana")
        for _ in range(self.settings.group_actions_per_hour):
            try:
                self.game.join_team(ana, "NOPE00")
            except ApiError:
                pass
        self.assertApiError("too_many_actions", self.game.create_class, ana, "Late class")

    # classes
    def test_classes(self):
        teacher, s1, s2, outsider = (self.join(n) for n in ("Profe", "Sofi", "Tomas", "Fuera"))
        cls = self.game.create_class(teacher, "SQL 8A")["class"]
        self.assertEqual(cls["role"], "owner")
        self.assertApiError("class_code_invalid", self.game.join_class, s1, "XXXXXX")
        self.assertEqual(self.game.join_class(s1, cls["code"].lower())["class"]["role"], "member")
        self.game.join_class(s2, cls["code"])
        self.game.join_class(s2, cls["code"])  # joining twice is harmless
        self.solve(s1, 1)
        self.game.submit(s2, None, 1, "SELECT 1", "en")
        self.game.submit(s2, None, 1, "SELECT 2", "en")
        self.game.unlock_hint(s2, None, 1, "en")

        view = self.game.class_view(teacher, cls["id"], None)
        self.assertEqual([r["alias"] for r in view["leaderboard"]], ["Sofi", "Tomas"])
        cells = {r["alias"]: r["cells"] for r in view["progress"]["rows"]}
        self.assertEqual(cells["Sofi"]["1"], {"status": "solved", "attempts": 1, "hint": False})
        self.assertEqual(cells["Tomas"]["1"], {"status": "stuck", "attempts": 2, "hint": True})
        self.assertEqual(cells["Tomas"]["2"]["status"], "none")
        self.assertEqual((view["progress"]["stuck"]["1"], view["progress"]["solved"]["1"]), (1, 1))

        student_view = self.game.class_view(s1, cls["id"], None)
        self.assertNotIn("progress", student_view)
        self.assertApiError("class_not_found", self.game.class_view, outsider, cls["id"], None)
        self.assertEqual([c["role"] for c in self.game.me(teacher, None)["classes"]], ["owner"])
        self.game.leave_class(s1, cls["id"])
        self.assertApiError("class_not_found", self.game.class_view, s1, cls["id"], None)
        self.assertApiError("class_name_invalid", self.game.create_class, teacher, "ab")

    def test_class_progress_counts_practice_after_the_season(self):
        teacher, s1 = self.join("Profe"), self.join("Sofi")
        cls = self.game.create_class(teacher, "Practice group")["class"]
        self.game.join_class(s1, cls["code"])
        self.clock.now = SEASON.end_ms + DAY
        self.solve(s1, 5, "es")
        view = self.game.class_view(teacher, cls["id"], None)
        self.assertEqual(view["leaderboard"][0]["solved"], 1)
        self.assertEqual(view["progress"]["rows"][0]["cells"]["5"]["status"], "solved")


@needs_keys
class StoreTests(unittest.TestCase):
    def setUp(self):
        self.db = make_database()
        self.store = Store(self.db)

    def tearDown(self):
        self.db.close()

    def test_rate_limiter_is_a_sliding_window(self):
        self.assertTrue(all(self.store.allow("k", 3, 1000, now) for now in (0, 10, 20)))
        self.assertFalse(self.store.allow("k", 3, 1000, 30))
        self.assertTrue(self.store.allow("k", 3, 1000, 1011))
        self.assertTrue(self.store.allow("other", 3, 1000, 30))

    def test_alias_is_unique_ignoring_case(self):
        self.store.create_player("Ana", "", "h1", 0)
        self.assertTrue(self.store.alias_taken("ANA"))


if __name__ == "__main__":
    unittest.main()
