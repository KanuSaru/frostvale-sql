"""Loads seasons from disk and pairs each one with its private answer key.

A season is a folder in backend/seasons/<id>/ with:
  season.json         dates, names, levels and the public challenge statements
  schema.<lang>.sql   CREATE TABLE statements, one file per language
  data.<lang>.sql     the visible rows players can query

Its answer key is private. It comes from SEASON_SECRETS (an environment
variable) or from <SECRETS_DIR>/<id>.json, and holds the reference solutions,
a hidden dataset per language, the paid hints and the explanations, plus
optional "checks": extra queries the tests grade, with the verdict they expect.
"""
from __future__ import annotations

import base64
import gzip
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .i18n import LANGS


@dataclass
class Season:
    id: str
    name: dict
    start_ms: int
    end_ms: int
    hint_penalty: float
    levels: list[dict]
    challenges: list[dict]
    schema_sql: dict[str, str]
    data_sql: dict[str, str]
    solutions: dict[str, dict[int, str]]
    hidden_data: dict[str, str]
    hints: dict[str, dict[int, str]]
    explanations: dict[str, dict[int, str]]
    checks: list[dict] = field(default_factory=list)  # extra test queries from the answer key
    tables: dict[str, list[dict]] = field(default_factory=dict)

    @property
    def by_id(self) -> dict[int, dict]:
        return {c["id"]: c for c in self.challenges}

    def state(self, now_ms: int) -> str:
        """One of "upcoming", "active" or "closed"."""
        if now_ms < self.start_ms:
            return "upcoming"
        if now_ms > self.end_ms:
            return "closed"
        return "active"

    def visible_sql(self, lang: str) -> str:
        return self.schema_sql[lang] + "\n" + self.data_sql[lang]

    def hidden_sql(self, lang: str) -> str:
        return self.schema_sql[lang] + "\n" + self.hidden_data[lang]


def _iso_ms(value: str) -> int:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError(f"Season dates need a UTC offset, got {value!r}")
    return int(dt.timestamp() * 1000)


def _decode_secrets(raw: str) -> dict:
    raw = raw.strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        return json.loads(raw)
    return json.loads(gzip.decompress(base64.b64decode(raw)).decode("utf-8"))


def describe_tables(sql: str) -> list[dict]:
    """Table metadata for the schema diagram and the editor's autocomplete."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(sql)
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
        tables = []
        for name in names:
            refs = {row[3]: {"table": row[2], "column": row[4]} for row in conn.execute(f'PRAGMA foreign_key_list("{name}")')}
            columns = [
                {"name": col[1], "type": (col[2] or "").lower(), "pk": bool(col[5]), "ref": refs.get(col[1])}
                for col in conn.execute(f'PRAGMA table_info("{name}")')
            ]
            rows = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            tables.append({"name": name, "rows": rows, "columns": columns})
        return tables
    finally:
        conn.close()


def _int_keys(d: dict) -> dict[int, str]:
    return {int(k): v for k, v in d.items()}


def load_season(folder: Path, key: dict) -> Season:
    meta = json.loads((folder / "season.json").read_text(encoding="utf-8"))
    sid = meta["id"]
    if sid != folder.name:
        raise RuntimeError(f"Season folder {folder.name!r} declares id {sid!r}; they must match.")
    points = {lv["id"]: lv["points"] for lv in meta["levels"]}
    challenges = []
    for c in meta["challenges"]:
        c = dict(c)
        c["points"] = points[c["level"]]
        challenges.append(c)
    ids = [c["id"] for c in challenges]

    missing = []
    for lang in LANGS:
        for part in ("solutions", "hints", "explanations"):
            have = set(int(k) for k in key.get(part, {}).get(lang, {}))
            if set(ids) - have:
                missing.append(f"{part}.{lang} for {sorted(set(ids) - have)}")
        if not key.get("hidden_data", {}).get(lang, "").strip():
            missing.append(f"hidden_data.{lang}")
    if missing:
        raise RuntimeError(f"Answer key for season {sid!r} is incomplete: " + "; ".join(missing))

    season = Season(
        id=sid,
        name=meta["name"],
        start_ms=_iso_ms(meta["start"]),
        end_ms=_iso_ms(meta["end"]),
        hint_penalty=float(meta.get("hint_penalty", 0.25)),
        levels=meta["levels"],
        challenges=challenges,
        schema_sql={lang: (folder / meta["schema"][lang]).read_text(encoding="utf-8") for lang in LANGS},
        data_sql={lang: (folder / meta["data"][lang]).read_text(encoding="utf-8") for lang in LANGS},
        solutions={lang: _int_keys(key["solutions"][lang]) for lang in LANGS},
        hidden_data={lang: key["hidden_data"][lang] for lang in LANGS},
        hints={lang: _int_keys(key["hints"][lang]) for lang in LANGS},
        explanations={lang: _int_keys(key["explanations"][lang]) for lang in LANGS},
        checks=list(key.get("checks", [])),
    )
    season.tables = {lang: describe_tables(season.visible_sql(lang)) for lang in LANGS}
    return season


def load_seasons(seasons_dir: str, secrets_dir: str, secrets_env: str = "") -> dict[str, Season]:
    """All seasons that have both a folder and an answer key, ordered by start date."""
    env_keys = _decode_secrets(secrets_env)
    seasons = []
    for folder in sorted(p for p in Path(seasons_dir).iterdir() if (p / "season.json").exists()):
        sid = folder.name
        key = env_keys.get(sid)
        if key is None:
            path = Path(secrets_dir) / f"{sid}.json"
            if not path.exists():
                raise RuntimeError(
                    f"No answer key for season {sid!r}. Put it in SEASON_SECRETS or in {path}."
                )
            key = json.loads(path.read_text(encoding="utf-8"))
        seasons.append(load_season(folder, key))
    if not seasons:
        raise RuntimeError(f"No seasons found in {seasons_dir}.")
    seasons.sort(key=lambda s: s.start_ms)
    return {s.id: s for s in seasons}


def pack_secrets(secrets_dir: str) -> str:
    """Every answer key in secrets_dir as one gzip+base64 string for SEASON_SECRETS."""
    bundle = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(secrets_dir).glob("*.json"))}
    raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, mtime=0)).decode("ascii")
