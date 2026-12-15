"""Runs player queries in isolated SQLite databases and grades them.

Each season has two datasets per language with the same tables:
- the visible one, which players see and query in the browser,
- a hidden one, kept in the private answer key.

A query only counts as correct when it matches the reference answer on both.
That stops "answers" typed in by hand, like SELECT 'Count Dracula'.

Every run happens in a fresh in-memory copy of a template database, with
ATTACH, DETACH and PRAGMA blocked, a time limit, and limits on query length
and rows returned. Verdicts carry a message code plus parameters; the API
turns them into text in the player's language (see i18n.py).
"""
from __future__ import annotations

import itertools
import json
import math
import sqlite3
import threading
import time
from collections import Counter
from dataclasses import dataclass, field

from .i18n import LANGS
from .seasons import Season

MAX_SQL_CHARS = 5000
MAX_ROWS = 2000
TIME_LIMIT_S = 2.0
PREVIEW_ROWS = 50
DATASETS = ("visible", "hidden")

_DENIED_ACTIONS = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA}


class QueryError(Exception):
    """An error that can be shown to the player once translated."""

    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list]


@dataclass
class Verdict:
    correct: bool
    code: str
    params: dict = field(default_factory=dict)


@dataclass
class Grade:
    verdict: Verdict
    result: QueryResult  # what the player sees: the run on the visible data


def _authorizer(action, *_args):
    return sqlite3.SQLITE_DENY if action in _DENIED_ACTIONS else sqlite3.SQLITE_OK


def _normalize(value):
    if value is None:
        return None
    if isinstance(value, float):
        if math.isfinite(value) and value == int(value):
            return int(value)
        return round(value, 4)
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, str):
        return value.strip()
    return value


def _key(row) -> str:
    return json.dumps(row, ensure_ascii=False, default=str)


def _columns_permuted(rows: list, expected: Counter) -> bool:
    """True if one reordering of the columns, the same for every row, turns rows into the expected ones."""
    # the width is the challenge's (compare checks it first), so there are at most a few permutations
    n = len(rows[0])
    for perm in itertools.permutations(range(n)):
        if perm != tuple(range(n)) and Counter(_key([r[i] for i in perm]) for r in rows) == expected:
            return True
    return False


def compare(challenge: dict, got: QueryResult, exp: QueryResult, lang: str) -> Verdict:
    """Compares a result with the expected one and explains the first difference found."""
    if not got.columns:
        return Verdict(False, "no_rows")
    if len(got.columns) != len(exp.columns):
        return Verdict(
            False,
            "column_count",
            {"got": len(got.columns), "expected": len(exp.columns), "columns": challenge["columns"][lang]},
        )

    g = [_key(r) for r in got.rows]
    e = [_key(r) for r in exp.rows]
    cg, ce = Counter(g), Counter(e)
    if cg == ce:
        if challenge["ordered"] and g != e:
            # where the order first goes wrong in the player's own rows; only reached once the rows
            # themselves are right, and the hidden data has its own check
            first_off = next(i for i, (a, b) in enumerate(zip(g, e)) if a != b)
            return Verdict(False, "order", {"first_off": first_off})
        return Verdict(True, "correct")

    counts = {"got": len(g), "expected": len(e)}
    if len(g) == len(e):
        if _columns_permuted(got.rows, ce):
            return Verdict(False, "column_order", {"columns": challenge["columns"][lang], "got": ", ".join(got.columns)})
        wrong = sum((cg - ce).values())
        return Verdict(False, "rows_differ", {"wrong": wrong, "total": len(g)})
    if len(g) > len(e):
        if set(cg) == set(ce):
            return Verdict(False, "duplicate_rows", counts)
        if not (ce - cg):
            return Verdict(False, "extra_rows", counts)
    elif not (cg - ce):
        return Verdict(False, "missing_rows", counts)
    return Verdict(False, "row_count", counts)


class Judge:
    """Grades queries for one season, in every language, on both datasets."""

    def __init__(self, season: Season):
        self.season = season
        self.challenges = season.by_id
        self._lock = threading.Lock()
        self._templates: dict[tuple[str, str], sqlite3.Connection] = {}
        for lang in LANGS:
            for dataset, sql in (("visible", season.visible_sql(lang)), ("hidden", season.hidden_sql(lang))):
                conn = sqlite3.connect(":memory:", check_same_thread=False)
                conn.executescript(sql)
                self._templates[(lang, dataset)] = conn

        self.expected: dict[tuple[str, str, int], QueryResult] = {}
        for lang in LANGS:
            for cid, sql in season.solutions[lang].items():
                for dataset in DATASETS:
                    try:
                        res = self.run(sql, lang, dataset)
                    except QueryError as exc:
                        raise RuntimeError(
                            f"{season.id}: the {lang} solution for challenge {cid} fails on the {dataset} data: "
                            f"{exc.code} {exc.params}"
                        ) from exc
                    if not res.rows:
                        raise RuntimeError(f"{season.id}: the {lang} solution for challenge {cid} returns no rows on the {dataset} data.")
                    self.expected[(lang, dataset, cid)] = res

    # ---- running ---------------------------------------------------------
    def _fresh_connection(self, lang: str, dataset: str) -> sqlite3.Connection:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        with self._lock:
            self._templates[(lang, dataset)].backup(conn)
        conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        conn.set_authorizer(_authorizer)
        return conn

    def run(self, sql: str, lang: str, dataset: str = "visible") -> QueryResult:
        sql = (sql or "").strip()
        if not sql:
            raise QueryError("empty")
        if len(sql) > MAX_SQL_CHARS:
            raise QueryError("too_long", max=MAX_SQL_CHARS)

        conn = self._fresh_connection(lang, dataset)
        deadline = time.monotonic() + TIME_LIMIT_S
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 5_000)
        try:
            cur = conn.execute(sql)
            columns = [d[0] for d in cur.description] if cur.description else []
            raw = cur.fetchmany(MAX_ROWS + 1) if columns else []
        except sqlite3.ProgrammingError as exc:
            if "one statement" in str(exc):
                raise QueryError("one_statement") from exc
            raise QueryError("sqlite", detail=str(exc)) from exc
        except sqlite3.Error as exc:
            text = str(exc)
            if "interrupted" in text:
                raise QueryError("timeout", seconds=f"{TIME_LIMIT_S:g}") from exc
            if "not authorized" in text:
                raise QueryError("not_allowed") from exc
            raise QueryError("sqlite", detail=text) from exc
        finally:
            conn.close()

        if len(raw) > MAX_ROWS:
            raise QueryError("too_many_rows", max=MAX_ROWS)
        return QueryResult(columns=columns, rows=[[_normalize(v) for v in row] for row in raw])

    # ---- grading ---------------------------------------------------------
    def grade(self, challenge_id: int, sql: str, lang: str) -> Grade:
        """Raises QueryError if the query fails on the visible data."""
        challenge = self.challenges[challenge_id]
        visible = self.run(sql, lang, "visible")
        verdict = compare(challenge, visible, self.expected[(lang, "visible", challenge_id)], lang)
        if not verdict.correct:
            return Grade(verdict, visible)
        try:
            hidden = self.run(sql, lang, "hidden")
        except QueryError:
            return Grade(Verdict(False, "hidden_mismatch"), visible)
        if not compare(challenge, hidden, self.expected[(lang, "hidden", challenge_id)], lang).correct:
            return Grade(Verdict(False, "hidden_mismatch"), visible)
        return Grade(Verdict(True, "correct"), visible)
