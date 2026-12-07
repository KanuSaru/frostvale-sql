"""The game rules, independent of any web framework.

main.py maps HTTP routes onto these methods. Every rule lives here so it can
be tested without a server: scoring, hint penalties, teams, classes, stats.
Errors are raised as ApiError(status, message_code, **params); the HTTP layer
translates the code into the player's language.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from datetime import datetime, timezone

from .config import Settings
from .i18n import DEFAULT_LANG, LANGS, t
from .judge import PREVIEW_ROWS, Judge, QueryError
from .seasons import Season
from .store import Conflict, Store

ALIAS_RE = re.compile(r"^[\w][\w .\-]{1,22}[\w.]$")
TEAM_RE = re.compile(r"^[\w][\w .\-]{1,28}[\w.]$")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
KINDS = ("players", "teams")
HOUR_MS = 3_600_000


class ApiError(Exception):
    def __init__(self, status: int, code: str, **params):
        super().__init__(code)
        self.status = status
        self.code = code
        self.params = params


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _code(text: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", text or "").upper()


def _lang(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


class Game:
    def __init__(self, settings: Settings, store: Store, seasons: dict[str, Season], clock=None, judges=None):
        self.settings = settings
        self.store = store
        self.seasons = seasons
        self.judges = judges or {sid: Judge(s) for sid, s in seasons.items()}
        self.clock = clock or (lambda: int(time.time() * 1000))

    # ---- helpers -----------------------------------------------------------
    def season(self, sid: str | None) -> Season:
        if not sid:
            return self.seasons[self.current_id()]
        season = self.seasons.get(sid)
        if season is None:
            raise ApiError(404, "season_not_found")
        return season

    def current_id(self) -> str:
        """The active season; else the next one to start; else the one that ended last."""
        now = self.clock()
        seasons = list(self.seasons.values())
        active = [s for s in seasons if s.state(now) == "active"]
        if active:
            return max(active, key=lambda s: s.start_ms).id
        upcoming = [s for s in seasons if s.state(now) == "upcoming"]
        if upcoming:
            return min(upcoming, key=lambda s: s.start_ms).id
        return max(seasons, key=lambda s: s.end_ms).id

    def _info(self, s: Season) -> dict:
        now = self.clock()
        return {
            "id": s.id,
            "name": s.name,
            "start": iso(s.start_ms),
            "end": iso(s.end_ms),
            "state": s.state(now),
            "now": iso(now),
        }

    def _challenge(self, s: Season, cid) -> dict:
        try:
            return s.by_id[int(cid)]
        except (KeyError, TypeError, ValueError):
            raise ApiError(404, "no_challenge") from None

    def _allow(self, bucket: str, limit: int, window_ms: int, code: str) -> None:
        if not self.store.allow(bucket, limit, window_ms, self.clock()):
            raise ApiError(429, code)

    def _discounted(self, s: Season, c: dict) -> int:
        return int(round(c["points"] * (1 - s.hint_penalty)))

    def _new_code(self) -> str:
        return "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))

    # ---- seasons -----------------------------------------------------------
    def seasons_list(self) -> dict:
        items = [self._info(s) for s in sorted(self.seasons.values(), key=lambda s: s.start_ms, reverse=True)]
        return {"current": self.current_id(), "seasons": items}

    def season_payload(self, sid: str | None) -> dict:
        s = self.season(sid)
        state = s.state(self.clock())
        closed, locked = state == "closed", state == "upcoming"
        challenges = []
        for c in s.challenges:
            # Before the start only the shape of the season is public, so nobody gets a head start.
            fields = ("id", "level", "points") if locked else ("id", "level", "points", "ordered", "columns", "concepts", "title", "prompt", "hint")
            item = {k: c[k] for k in fields}
            item["discounted"] = self._discounted(s, c)
            if closed:  # the season is over: everything becomes practice material
                item["solution"] = {lang: s.solutions[lang][c["id"]] for lang in LANGS}
                item["hint2"] = {lang: s.hints[lang][c["id"]] for lang in LANGS}
                item["explanation"] = {lang: s.explanations[lang][c["id"]] for lang in LANGS}
            challenges.append(item)
        payload = {
            "season": self._info(s),
            "levels": s.levels,
            "hint_penalty": s.hint_penalty,
            "schema": {lang: {"sql": s.visible_sql(lang), "tables": s.tables[lang]} for lang in LANGS},
            "challenges": challenges,
            "locked": locked,
            "stats": self.stats(s.id),
        }
        if closed:
            payload["summary"] = self.summary(s.id)
        return payload

    def stats(self, sid: str | None) -> dict:
        s = self.season(sid)
        per = self.store.challenge_stats(s.id)
        empty = {"solvers": 0, "attempters": 0, "first_blood": None}
        return {
            "challenges": {str(c["id"]): per.get(c["id"], empty) for c in s.challenges},
            "totals": self.store.season_totals(s.id),
        }

    def summary(self, sid: str | None) -> dict:
        """The post-season recap: podiums and the easiest and hardest challenges."""
        s = self.season(sid)
        per = self.store.challenge_stats(s.id)
        tried = [(cid, v) for cid, v in per.items() if v["attempters"]]
        most = max(tried, key=lambda kv: (kv[1]["solvers"], -kv[0]), default=None)
        hardest = min(tried, key=lambda kv: (kv[1]["solvers"] / kv[1]["attempters"], -kv[0]), default=None)
        return {
            "totals": self.store.season_totals(s.id),
            "players": [self._public_row(r) for r in self.store.players_board(s.id, 3)],
            "teams": [self._public_row(r) for r in self.store.teams_board(s.id, 3)],
            "most_solved": {"id": most[0], **most[1]} if most else None,
            "hardest": {"id": hardest[0], **hardest[1]} if hardest else None,
        }

    @staticmethod
    def _public_row(row: dict) -> dict:
        return {k: v for k, v in row.items() if k != "id"}

    # ---- players -------------------------------------------------------------
    def register(self, alias: str, school: str, ip: str) -> dict:
        alias, school = _clean(alias), _clean(school)[:40]
        if not ALIAS_RE.match(alias):
            raise ApiError(422, "alias_invalid")
        self._allow(f"register:{ip}", self.settings.registrations_per_hour, HOUR_MS, "too_many_signups")
        if self.store.alias_taken(alias):
            raise ApiError(409, "alias_taken")
        token = secrets.token_urlsafe(24)
        try:
            pid = self.store.create_player(alias, school, hash_token(token), self.clock())
        except Conflict:
            raise ApiError(409, "alias_taken") from None
        return {"id": pid, "alias": alias, "school": school, "token": token}

    def authenticate(self, authorization: str | None) -> dict:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise ApiError(401, "need_auth")
        player = self.store.player_by_token_hash(hash_token(token.strip()))
        if not player:
            raise ApiError(401, "bad_token")
        if player["banned"]:
            raise ApiError(403, "banned")
        return player

    def me(self, player: dict, sid: str | None) -> dict:
        s = self.season(sid)
        pid = player["id"]
        solved = self.store.correct_ids(s.id, pid)
        row = next((r for r in self.store.players_board(s.id, None) if r["id"] == pid), None)
        by_level = []
        for lv in s.levels:
            ids = [c["id"] for c in s.challenges if c["level"] == lv["id"]]
            by_level.append({"level": lv["id"], "solved": len(set(ids) & set(solved)), "total": len(ids)})
        hints = self.store.hint_ids(s.id, pid)
        first_bloods = row["first_bloods"] if row else 0
        return {
            "alias": player["alias"],
            "school": player["school"],
            "season": s.id,
            "solved": solved,
            "points": self.store.season_points(s.id, pid),
            "position": row["position"] if row else None,
            "first_bloods": first_bloods,
            "hints": hints,
            "by_level": by_level,
            "badges": self._badges(s, solved, hints, by_level, first_bloods, self.store.first_try_ids(s.id, pid)),
            "team": self._team_info(pid),
            "classes": [self._class_info(c, pid) for c in self.store.classes_for(pid)],
        }

    @staticmethod
    def _badges(s: Season, solved: list, hints: list, by_level: list, first_bloods: int, first_try: list) -> list[dict]:
        """What the player has earned, in a fixed order. `n` is a count where the badge has one."""
        out = []
        if first_bloods:
            out.append({"id": "first_blood", "n": first_bloods})
        if first_try:
            out.append({"id": "first_try", "n": len(first_try)})
        out += [{"id": "level", "level": lv["level"]} for lv in by_level if lv["total"] and lv["solved"] == lv["total"]]
        if len(solved) == len(s.challenges):
            out.append({"id": "all_clear"})
            if not set(hints) & set(solved):
                out.append({"id": "no_hints"})
        return out

    # ---- playing -------------------------------------------------------------
    def submit(self, player: dict, sid: str | None, challenge_id, sql: str, lang: str | None) -> dict:
        s = self.season(sid)
        c = self._challenge(s, challenge_id)
        lang = _lang(lang)
        now = self.clock()
        state = s.state(now)
        if state == "upcoming":
            raise ApiError(403, "season_pending", start=iso(s.start_ms))
        self._allow(f"submit:{player['id']}", self.settings.submits_per_minute, 60_000, "slow_down")
        in_season = state == "active"
        pid, cid = player["id"], c["id"]

        try:
            grade = self.judges[s.id].grade(cid, sql, lang)
        except QueryError as exc:
            self.store.record_submission(s.id, pid, cid, lang, False, in_season, now)
            return {
                "correct": False,
                "error": True,
                "message": t(exc.code, lang, **exc.params),
                "code": exc.code,
                "season_state": state,
                "lang": lang,
            }

        verdict = grade.verdict
        self.store.record_submission(s.id, pid, cid, lang, verdict.correct, in_season, now)
        new_solve, points, first_blood = False, 0, False
        if verdict.correct and in_season:
            used_hint = cid in self.store.hint_ids(s.id, pid)
            points = self._discounted(s, c) if used_hint else c["points"]
            team = self.store.team_of(pid)
            new_solve = self.store.add_solve(s.id, pid, cid, points, team["id"] if team else None, now)
            first_blood = new_solve and self.store.first_blood_of(s.id, cid) == pid

        message = t(verdict.code, lang, **verdict.params)
        if verdict.correct and not in_season:
            message += " " + t("closed_no_points", lang)
        response = {
            "correct": verdict.correct,
            "error": False,
            "message": message,
            "code": verdict.code,
            "new_solve": new_solve,
            "points": points if new_solve else 0,
            "first_blood": first_blood,
            # counts and positions about the player's own result, for the page to point at
            # (the same facts the message states; never anything from the hidden data)
            "details": {k: v for k, v in verdict.params.items() if isinstance(v, int)},
            "columns": grade.result.columns,
            "rows": grade.result.rows[:PREVIEW_ROWS],
            "total_rows": len(grade.result.rows),
            "season_state": state,
            "lang": lang,
        }
        if verdict.correct:
            response["review"] = {"explanation": s.explanations[lang][cid], "solution": s.solutions[lang][cid]}
        return response

    def unlock_hint(self, player: dict | None, sid: str | None, challenge_id, lang: str | None) -> dict:
        """The second hint. During the season it lowers the points this challenge is worth."""
        s = self.season(sid)
        c = self._challenge(s, challenge_id)
        lang = _lang(lang)
        hint = s.hints[lang][c["id"]]
        state = s.state(self.clock())
        if state == "closed":
            return {"hint": hint, "cost": 0}
        if state == "upcoming":
            raise ApiError(403, "season_pending", start=iso(s.start_ms))
        if player is None:
            raise ApiError(401, "need_auth")
        if c["id"] in self.store.correct_ids(s.id, player["id"]):
            return {"hint": hint, "cost": 0}  # already solved: nothing left to lose
        self.store.unlock_hint(s.id, player["id"], c["id"], self.clock())
        return {"hint": hint, "cost": c["points"] - self._discounted(s, c)}

    def review(self, player: dict | None, sid: str | None, challenge_id, lang: str | None) -> dict:
        """Explanation and reference solution: for solvers, or for everyone once the season ends."""
        s = self.season(sid)
        c = self._challenge(s, challenge_id)
        lang = _lang(lang)
        if s.state(self.clock()) != "closed":
            if player is None:
                raise ApiError(401, "need_auth")
            if c["id"] not in self.store.correct_ids(s.id, player["id"]):
                raise ApiError(403, "review_locked")
        return {"explanation": s.explanations[lang][c["id"]], "solution": s.solutions[lang][c["id"]]}

    def leaderboard(self, sid: str | None, kind: str = "players") -> dict:
        s = self.season(sid)
        if kind not in KINDS:
            raise ApiError(422, "bad_kind")
        rows = self.store.players_board(s.id) if kind == "players" else self.store.teams_board(s.id)
        return {
            "season": self._info(s),
            "kind": kind,
            "final": s.state(self.clock()) == "closed",
            "rows": [self._public_row(r) for r in rows],
        }

    # ---- teams -----------------------------------------------------------------
    def _team_info(self, pid: int) -> dict | None:
        team = self.store.team_of(pid)
        if not team:
            return None
        return {
            "name": team["name"],
            "code": team["code"],
            "members": [m["alias"] for m in self.store.team_members(team["id"])],
            "max": self.settings.team_max_size,
        }

    def create_team(self, player: dict, name: str) -> dict:
        pid = player["id"]
        name = _clean(name)
        if not TEAM_RE.match(name):
            raise ApiError(422, "team_name_invalid")
        self._allow(f"groups:{pid}", self.settings.group_actions_per_hour, HOUR_MS, "too_many_actions")
        if self.store.team_of(pid):
            raise ApiError(409, "already_in_team")
        if self.store.team_name_taken(name):
            raise ApiError(409, "team_name_taken")
        for _ in range(5):
            try:
                self.store.create_team(name, self._new_code(), pid, self.clock())
                break
            except Conflict:
                if self.store.team_name_taken(name):
                    raise ApiError(409, "team_name_taken") from None
                if self.store.team_of(pid):
                    raise ApiError(409, "already_in_team") from None
        else:  # five code collisions in a row: practically impossible
            raise RuntimeError("Could not generate a unique team code.")
        return {"team": self._team_info(pid)}

    def join_team(self, player: dict, code: str) -> dict:
        pid = player["id"]
        self._allow(f"groups:{pid}", self.settings.group_actions_per_hour, HOUR_MS, "too_many_actions")
        team = self.store.team_by_code(_code(code))
        if not team:
            raise ApiError(404, "team_code_invalid")
        current = self.store.team_of(pid)
        if current:
            if current["id"] == team["id"]:
                return {"team": self._team_info(pid)}
            raise ApiError(409, "already_in_team")
        try:
            joined = self.store.join_team(team["id"], pid, self.settings.team_max_size, self.clock())
        except Conflict:
            raise ApiError(409, "already_in_team") from None
        if not joined:
            raise ApiError(409, "team_full", max=self.settings.team_max_size)
        return {"team": self._team_info(pid)}

    def leave_team(self, player: dict) -> dict:
        if not self.store.leave_team(player["id"]):
            raise ApiError(409, "not_in_team")
        return {"team": None}

    # ---- classes -----------------------------------------------------------------
    @staticmethod
    def _class_info(cls: dict, pid: int) -> dict:
        return {"id": cls["id"], "name": cls["name"], "code": cls["code"],
                "role": "owner" if cls["owner_id"] == pid else "member"}

    def create_class(self, player: dict, name: str) -> dict:
        pid = player["id"]
        name = _clean(name)
        if not 3 <= len(name) <= 40:
            raise ApiError(422, "class_name_invalid")
        self._allow(f"groups:{pid}", self.settings.group_actions_per_hour, HOUR_MS, "too_many_actions")
        for _ in range(5):
            try:
                cid = self.store.create_class(name, self._new_code(), pid, self.clock())
                break
            except Conflict:
                continue
        else:
            raise RuntimeError("Could not generate a unique class code.")
        return {"class": self._class_info(self.store.class_by_id(cid), pid)}

    def join_class(self, player: dict, code: str) -> dict:
        pid = player["id"]
        self._allow(f"groups:{pid}", self.settings.group_actions_per_hour, HOUR_MS, "too_many_actions")
        cls = self.store.class_by_code(_code(code))
        if not cls:
            raise ApiError(404, "class_code_invalid")
        self.store.join_class(cls["id"], pid, self.clock())
        return {"class": self._class_info(cls, pid)}

    def leave_class(self, player: dict, class_id) -> dict:
        if not self.store.leave_class(int(class_id), player["id"]):
            raise ApiError(404, "class_not_found")
        return {"left": int(class_id)}

    def class_view(self, player: dict, class_id, sid: str | None) -> dict:
        """The class leaderboard for a season; whoever created it also sees who got stuck where."""
        pid = player["id"]
        cls = self.store.class_by_id(int(class_id))
        if not cls or (cls["owner_id"] != pid and not self.store.is_class_member(cls["id"], pid)):
            raise ApiError(404, "class_not_found")
        s = self.season(sid)
        members = self.store.class_members(cls["id"])
        progress = self.store.class_progress(s.id, cls["id"])
        hints = {(h["player_id"], h["challenge_id"]) for h in self.store.class_hints(s.id, cls["id"])}
        points = self.store.class_points(s.id, cls["id"])
        cells: dict[int, dict[int, dict]] = {}
        for p in progress:
            cells.setdefault(p["player_id"], {})[p["challenge_id"]] = p

        board = []
        for m in members:
            mine = cells.get(m["id"], {})
            board.append({
                "alias": m["alias"],
                "school": m["school"],
                "solved": sum(1 for v in mine.values() if v["solved"]),
                "points": points.get(m["id"], 0),
                "attempts": sum(v["attempts"] for v in mine.values()),
            })
        board.sort(key=lambda r: (-r["solved"], -r["points"], r["attempts"], r["alias"].lower()))
        for i, r in enumerate(board, 1):
            r["position"] = i

        result = {
            "class": self._class_info(cls, pid),
            "season": self._info(s),
            "leaderboard": board,
        }
        if cls["owner_id"] == pid:
            ids = [c["id"] for c in s.challenges]
            rows, stuck, solved = [], {i: 0 for i in ids}, {i: 0 for i in ids}
            for m in members:
                mine = cells.get(m["id"], {})
                row_cells = {}
                for cid in ids:
                    p = mine.get(cid)
                    status = "none" if not p else ("solved" if p["solved"] else "stuck")
                    if status == "stuck":
                        stuck[cid] += 1
                    elif status == "solved":
                        solved[cid] += 1
                    row_cells[str(cid)] = {"status": status, "attempts": p["attempts"] if p else 0,
                                           "hint": (m["id"], cid) in hints}
                rows.append({"alias": m["alias"], "cells": row_cells})
            result["progress"] = {
                "challenges": ids,
                "rows": rows,
                "stuck": {str(k): v for k, v in stuck.items()},
                "solved": {str(k): v for k, v in solved.items()},
            }
        return result

    # ---- admin ---------------------------------------------------------------------
    def ban(self, admin_token: str, alias: str, banned: bool) -> dict:
        expected = self.settings.admin_token.encode()
        if not expected or not secrets.compare_digest((admin_token or "").encode(), expected):
            raise ApiError(403, "admin_denied")
        if not self.store.set_banned(alias, banned):
            raise ApiError(404, "no_alias")
        return {"alias": alias, "banned": banned}


def build_game(settings: Settings | None = None, clock=None) -> Game:
    from .db import connect
    from .seasons import load_seasons

    settings = settings or Settings()
    seasons = load_seasons(settings.seasons_dir, settings.secrets_dir, settings.season_secrets)
    store = Store(connect(settings.database_url, settings.db_path))
    return Game(settings, store, seasons, clock)
