"""Everything the game remembers: players, teams, classes, submissions, solves,
hint unlocks and rate-limit events.

The SQL here runs unchanged on SQLite and Postgres (see db.py). Times are
stored as epoch milliseconds.
"""
from __future__ import annotations

import random

from .db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id {pk},
    alias TEXT NOT NULL,
    alias_key TEXT NOT NULL UNIQUE,
    school TEXT NOT NULL DEFAULT '',
    token_hash TEXT NOT NULL UNIQUE,
    created_at BIGINT NOT NULL,
    banned INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS teams (
    id {pk},
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    created_by BIGINT NOT NULL REFERENCES players(id),
    created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS team_members (
    team_id BIGINT NOT NULL REFERENCES teams(id),
    player_id BIGINT NOT NULL UNIQUE REFERENCES players(id),
    joined_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS classrooms (
    id {pk},
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    owner_id BIGINT NOT NULL REFERENCES players(id),
    created_at BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS classroom_members (
    classroom_id BIGINT NOT NULL REFERENCES classrooms(id),
    player_id BIGINT NOT NULL REFERENCES players(id),
    joined_at BIGINT NOT NULL,
    PRIMARY KEY (classroom_id, player_id)
);
CREATE TABLE IF NOT EXISTS submissions (
    id {pk},
    season_id TEXT NOT NULL,
    player_id BIGINT NOT NULL REFERENCES players(id),
    challenge_id INTEGER NOT NULL,
    lang TEXT NOT NULL,
    correct INTEGER NOT NULL,
    in_season INTEGER NOT NULL,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_submissions_season ON submissions (season_id, challenge_id, player_id);
CREATE INDEX IF NOT EXISTS idx_submissions_player ON submissions (player_id, season_id);
CREATE TABLE IF NOT EXISTS solves (
    season_id TEXT NOT NULL,
    player_id BIGINT NOT NULL REFERENCES players(id),
    challenge_id INTEGER NOT NULL,
    points INTEGER NOT NULL,
    team_id BIGINT REFERENCES teams(id),
    solved_at BIGINT NOT NULL,
    PRIMARY KEY (season_id, player_id, challenge_id)
);
CREATE TABLE IF NOT EXISTS hint_unlocks (
    season_id TEXT NOT NULL,
    player_id BIGINT NOT NULL REFERENCES players(id),
    challenge_id INTEGER NOT NULL,
    unlocked_at BIGINT NOT NULL,
    PRIMARY KEY (season_id, player_id, challenge_id)
);
CREATE TABLE IF NOT EXISTS rate_events (
    bucket TEXT NOT NULL,
    at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rate_events ON rate_events (bucket, at);
"""

_PK = {"sqlite": "INTEGER PRIMARY KEY", "postgres": "BIGSERIAL PRIMARY KEY"}

# First solver of each challenge in a season (banned players excluded).
_FIRST_BLOODS = """
SELECT challenge_id, player_id FROM (
    SELECT s.challenge_id, s.player_id,
           ROW_NUMBER() OVER (PARTITION BY s.challenge_id ORDER BY s.solved_at, s.player_id) AS rn
    FROM solves s
    JOIN players p ON p.id = s.player_id
    WHERE s.season_id = ? AND p.banned = 0
) ranked
WHERE rn = 1
"""


class Conflict(Exception):
    """A unique value (alias, team name, code) is already taken."""


class Store:
    def __init__(self, db: Database):
        self.db = db
        db.executescript(SCHEMA.format(pk=_PK[db.dialect]))

    # ---- players ---------------------------------------------------------
    def create_player(self, alias: str, school: str, token_hash: str, now: int) -> int:
        try:
            row = self.db.one(
                "INSERT INTO players (alias, alias_key, school, token_hash, created_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
                (alias, alias.lower(), school, token_hash, now),
            )
        except self.db.IntegrityError as exc:
            raise Conflict(alias) from exc
        return row["id"]

    def player_by_token_hash(self, token_hash: str) -> dict | None:
        return self.db.one("SELECT id, alias, school, banned FROM players WHERE token_hash = ?", (token_hash,))

    def alias_taken(self, alias: str) -> bool:
        return self.db.one("SELECT id FROM players WHERE alias_key = ?", (alias.lower(),)) is not None

    def set_banned(self, alias: str, banned: bool) -> bool:
        return self.db.execute("UPDATE players SET banned = ? WHERE alias_key = ?", (int(banned), alias.lower())) > 0

    # ---- teams -----------------------------------------------------------
    def create_team(self, name: str, code: str, player_id: int, now: int) -> int:
        try:
            with self.db.tx() as t:
                row = t.one(
                    "INSERT INTO teams (name, name_key, code, created_by, created_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
                    (name, name.lower(), code, player_id, now),
                )
                t.execute(
                    "INSERT INTO team_members (team_id, player_id, joined_at) VALUES (?, ?, ?)",
                    (row["id"], player_id, now),
                )
        except self.db.IntegrityError as exc:
            raise Conflict(code) from exc
        return row["id"]

    def team_name_taken(self, name: str) -> bool:
        return self.db.one("SELECT id FROM teams WHERE name_key = ?", (name.lower(),)) is not None

    def team_by_code(self, code: str) -> dict | None:
        return self.db.one("SELECT id, name, code FROM teams WHERE code = ?", (code,))

    def team_of(self, player_id: int) -> dict | None:
        return self.db.one(
            "SELECT t.id, t.name, t.code FROM teams t JOIN team_members m ON m.team_id = t.id WHERE m.player_id = ?",
            (player_id,),
        )

    def team_members(self, team_id: int) -> list[dict]:
        return self.db.query(
            "SELECT p.id, p.alias FROM team_members m JOIN players p ON p.id = m.player_id "
            "WHERE m.team_id = ? ORDER BY m.joined_at, p.id",
            (team_id,),
        )

    def join_team(self, team_id: int, player_id: int, max_size: int, now: int) -> bool:
        """False if the team is already full. Conflict if the player is already on a team."""
        try:
            with self.db.tx() as t:
                n = t.one("SELECT COUNT(*) AS n FROM team_members WHERE team_id = ?", (team_id,))["n"]
                if n >= max_size:
                    return False
                t.execute(
                    "INSERT INTO team_members (team_id, player_id, joined_at) VALUES (?, ?, ?)", (team_id, player_id, now)
                )
        except self.db.IntegrityError as exc:
            raise Conflict(player_id) from exc
        return True

    def leave_team(self, player_id: int) -> bool:
        return self.db.execute("DELETE FROM team_members WHERE player_id = ?", (player_id,)) > 0

    # ---- classes ---------------------------------------------------------
    def create_class(self, name: str, code: str, owner_id: int, now: int) -> int:
        try:
            row = self.db.one(
                "INSERT INTO classrooms (name, code, owner_id, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                (name, code, owner_id, now),
            )
        except self.db.IntegrityError as exc:
            raise Conflict(code) from exc
        return row["id"]

    def class_by_code(self, code: str) -> dict | None:
        return self.db.one("SELECT id, name, code, owner_id FROM classrooms WHERE code = ?", (code,))

    def class_by_id(self, class_id: int) -> dict | None:
        return self.db.one("SELECT id, name, code, owner_id FROM classrooms WHERE id = ?", (class_id,))

    def join_class(self, class_id: int, player_id: int, now: int) -> None:
        self.db.execute(
            "INSERT INTO classroom_members (classroom_id, player_id, joined_at) VALUES (?, ?, ?) "
            "ON CONFLICT (classroom_id, player_id) DO NOTHING",
            (class_id, player_id, now),
        )

    def leave_class(self, class_id: int, player_id: int) -> bool:
        return self.db.execute(
            "DELETE FROM classroom_members WHERE classroom_id = ? AND player_id = ?", (class_id, player_id)
        ) > 0

    def is_class_member(self, class_id: int, player_id: int) -> bool:
        return self.db.one(
            "SELECT 1 AS ok FROM classroom_members WHERE classroom_id = ? AND player_id = ?", (class_id, player_id)
        ) is not None

    def classes_for(self, player_id: int) -> list[dict]:
        return self.db.query(
            "SELECT id, name, code, owner_id FROM classrooms WHERE owner_id = ? "
            "UNION "
            "SELECT c.id, c.name, c.code, c.owner_id FROM classrooms c "
            "JOIN classroom_members m ON m.classroom_id = c.id WHERE m.player_id = ? "
            "ORDER BY id",
            (player_id, player_id),
        )

    def class_members(self, class_id: int) -> list[dict]:
        return self.db.query(
            "SELECT p.id, p.alias, p.school FROM classroom_members m JOIN players p ON p.id = m.player_id "
            "WHERE m.classroom_id = ? AND p.banned = 0 ORDER BY p.alias_key",
            (class_id,),
        )

    def class_progress(self, season_id: str, class_id: int) -> list[dict]:
        """Attempts and solved flag per member and challenge, practice included."""
        return self.db.query(
            "SELECT x.player_id, x.challenge_id, COUNT(*) AS attempts, MAX(x.correct) AS solved "
            "FROM submissions x JOIN classroom_members m ON m.player_id = x.player_id AND m.classroom_id = ? "
            "WHERE x.season_id = ? GROUP BY x.player_id, x.challenge_id",
            (class_id, season_id),
        )

    def class_hints(self, season_id: str, class_id: int) -> list[dict]:
        return self.db.query(
            "SELECT h.player_id, h.challenge_id FROM hint_unlocks h "
            "JOIN classroom_members m ON m.player_id = h.player_id AND m.classroom_id = ? WHERE h.season_id = ?",
            (class_id, season_id),
        )

    def class_points(self, season_id: str, class_id: int) -> dict[int, int]:
        rows = self.db.query(
            "SELECT s.player_id, SUM(s.points) AS points FROM solves s "
            "JOIN classroom_members m ON m.player_id = s.player_id AND m.classroom_id = ? "
            "WHERE s.season_id = ? GROUP BY s.player_id",
            (class_id, season_id),
        )
        return {r["player_id"]: r["points"] for r in rows}

    # ---- submissions, solves and hints -----------------------------------
    def record_submission(
        self, season_id: str, player_id: int, challenge_id: int, lang: str, correct: bool, in_season: bool, now: int
    ) -> None:
        self.db.execute(
            "INSERT INTO submissions (season_id, player_id, challenge_id, lang, correct, in_season, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (season_id, player_id, challenge_id, lang, int(correct), int(in_season), now),
        )

    def add_solve(self, season_id: str, player_id: int, challenge_id: int, points: int, team_id, now: int) -> bool:
        """True if this is the player's first in-season solve of the challenge."""
        return self.db.execute(
            "INSERT INTO solves (season_id, player_id, challenge_id, points, team_id, solved_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (season_id, player_id, challenge_id) DO NOTHING",
            (season_id, player_id, challenge_id, points, team_id, now),
        ) == 1

    def correct_ids(self, season_id: str, player_id: int) -> list[int]:
        """Challenges the player has answered correctly, in the season or in practice."""
        rows = self.db.query(
            "SELECT DISTINCT challenge_id FROM submissions WHERE season_id = ? AND player_id = ? AND correct = 1 "
            "ORDER BY challenge_id",
            (season_id, player_id),
        )
        return [r["challenge_id"] for r in rows]

    def first_try_ids(self, season_id: str, player_id: int) -> list[int]:
        """Challenges whose first submission by the player (failed queries included) was correct."""
        rows = self.db.query(
            "SELECT s.challenge_id FROM submissions s WHERE s.season_id = ? AND s.player_id = ? AND s.correct = 1 "
            "AND NOT EXISTS (SELECT 1 FROM submissions p WHERE p.season_id = s.season_id AND p.player_id = s.player_id "
            "AND p.challenge_id = s.challenge_id AND p.id < s.id) ORDER BY s.challenge_id",
            (season_id, player_id),
        )
        return [r["challenge_id"] for r in rows]

    def season_points(self, season_id: str, player_id: int) -> int:
        row = self.db.one(
            "SELECT COALESCE(SUM(points), 0) AS points FROM solves WHERE season_id = ? AND player_id = ?",
            (season_id, player_id),
        )
        return int(row["points"])

    def unlock_hint(self, season_id: str, player_id: int, challenge_id: int, now: int) -> bool:
        return self.db.execute(
            "INSERT INTO hint_unlocks (season_id, player_id, challenge_id, unlocked_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (season_id, player_id, challenge_id) DO NOTHING",
            (season_id, player_id, challenge_id, now),
        ) == 1

    def hint_ids(self, season_id: str, player_id: int) -> list[int]:
        rows = self.db.query(
            "SELECT challenge_id FROM hint_unlocks WHERE season_id = ? AND player_id = ? ORDER BY challenge_id",
            (season_id, player_id),
        )
        return [r["challenge_id"] for r in rows]

    # ---- leaderboards and stats --------------------------------------------
    def players_board(self, season_id: str, limit: int | None = 100) -> list[dict]:
        """Sorted by points; ties go to whoever reached that score first."""
        rows = self.db.query(
            f"""
            WITH fb AS ({_FIRST_BLOODS})
            SELECT p.id, p.alias, p.school,
                   SUM(s.points) AS points,
                   COUNT(*) AS solved,
                   MAX(s.solved_at) AS last_solve,
                   (SELECT COUNT(*) FROM fb WHERE fb.player_id = p.id) AS first_bloods,
                   (SELECT COUNT(*) FROM submissions x
                     WHERE x.player_id = p.id AND x.season_id = ? AND x.in_season = 1) AS attempts,
                   (SELECT t.name FROM team_members m JOIN teams t ON t.id = m.team_id
                     WHERE m.player_id = p.id) AS team
            FROM players p
            JOIN solves s ON s.player_id = p.id AND s.season_id = ?
            WHERE p.banned = 0
            GROUP BY p.id, p.alias, p.school
            ORDER BY points DESC, last_solve ASC, p.id ASC
            LIMIT ?
            """,
            (season_id, season_id, season_id, limit if limit is not None else 1_000_000),
        )
        return [{"position": i, **r} for i, r in enumerate(rows, 1)]

    def teams_board(self, season_id: str, limit: int = 100) -> list[dict]:
        """A team scores each challenge once: the best points any member got for it,
        counted when the first member solved it while on the team."""
        rows = self.db.query(
            """
            WITH tc AS (
                SELECT s.team_id, s.challenge_id, MAX(s.points) AS points, MIN(s.solved_at) AS first_at
                FROM solves s
                JOIN players p ON p.id = s.player_id
                WHERE s.season_id = ? AND s.team_id IS NOT NULL AND p.banned = 0
                GROUP BY s.team_id, s.challenge_id
            )
            SELECT t.id, t.name,
                   SUM(tc.points) AS points,
                   COUNT(*) AS solved,
                   MAX(tc.first_at) AS last_solve,
                   (SELECT COUNT(*) FROM team_members m WHERE m.team_id = t.id) AS members
            FROM tc
            JOIN teams t ON t.id = tc.team_id
            GROUP BY t.id, t.name
            ORDER BY points DESC, last_solve ASC, t.id ASC
            LIMIT ?
            """,
            (season_id, limit),
        )
        return [{"position": i, **r} for i, r in enumerate(rows, 1)]

    def challenge_stats(self, season_id: str) -> dict[int, dict]:
        stats: dict[int, dict] = {}

        def slot(cid):
            return stats.setdefault(cid, {"solvers": 0, "attempters": 0, "first_blood": None})

        for r in self.db.query(
            "SELECT x.challenge_id, COUNT(DISTINCT x.player_id) AS n FROM submissions x "
            "JOIN players p ON p.id = x.player_id "
            "WHERE x.season_id = ? AND x.in_season = 1 AND p.banned = 0 GROUP BY x.challenge_id",
            (season_id,),
        ):
            slot(r["challenge_id"])["attempters"] = r["n"]
        for r in self.db.query(
            "SELECT s.challenge_id, COUNT(*) AS n FROM solves s JOIN players p ON p.id = s.player_id "
            "WHERE s.season_id = ? AND p.banned = 0 GROUP BY s.challenge_id",
            (season_id,),
        ):
            slot(r["challenge_id"])["solvers"] = r["n"]
        for r in self.db.query(
            f"SELECT fb.challenge_id, p.alias FROM ({_FIRST_BLOODS}) fb JOIN players p ON p.id = fb.player_id",
            (season_id,),
        ):
            slot(r["challenge_id"])["first_blood"] = r["alias"]
        return stats

    def first_blood_of(self, season_id: str, challenge_id: int) -> int | None:
        row = self.db.one(
            f"SELECT player_id FROM ({_FIRST_BLOODS}) fb WHERE fb.challenge_id = ?", (season_id, challenge_id)
        )
        return row["player_id"] if row else None

    def season_totals(self, season_id: str) -> dict:
        row = self.db.one(
            "SELECT COUNT(DISTINCT x.player_id) AS players, COUNT(*) AS submissions FROM submissions x "
            "JOIN players p ON p.id = x.player_id WHERE x.season_id = ? AND x.in_season = 1 AND p.banned = 0",
            (season_id,),
        )
        solves = self.db.one(
            "SELECT COUNT(*) AS n FROM solves s JOIN players p ON p.id = s.player_id "
            "WHERE s.season_id = ? AND p.banned = 0",
            (season_id,),
        )
        return {"players": row["players"], "submissions": row["submissions"], "solves": solves["n"]}

    # ---- rate limits -------------------------------------------------------
    def allow(self, bucket: str, limit: int, window_ms: int, now: int) -> bool:
        """Sliding-window limiter shared by every API instance."""
        with self.db.tx() as t:
            t.execute("DELETE FROM rate_events WHERE bucket = ? AND at < ?", (bucket, now - window_ms))
            if random.random() < 0.01:  # occasionally drop stale buckets nobody uses any more
                t.execute("DELETE FROM rate_events WHERE at < ?", (now - 86_400_000,))
            n = t.one("SELECT COUNT(*) AS n FROM rate_events WHERE bucket = ?", (bucket,))["n"]
            if n >= limit:
                return False
            t.execute("INSERT INTO rate_events (bucket, at) VALUES (?, ?)", (bucket, now))
        return True
