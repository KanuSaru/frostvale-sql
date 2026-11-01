"""HTTP tests for the FastAPI layer. They need the packages in requirements-dev.txt.

    cd backend && pytest

The game rules themselves are covered in test_core.py; these check the routes,
status codes, auth headers, languages and CORS.
"""
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.judge import Judge  # noqa: E402
from app.seasons import load_seasons  # noqa: E402

BASE = Settings()
try:
    SEASONS = load_seasons(BASE.seasons_dir, BASE.secrets_dir, BASE.season_secrets)
except RuntimeError:
    pytest.skip("private answer keys not found", allow_module_level=True)

from app.main import create_app  # noqa: E402

SEASON = next(iter(SEASONS.values()))
SID = SEASON.id
DAY = 86_400_000


def typed_in(cid, lang="en"):
    """The visible answer typed in as literals: passes on visible data, fails the hidden check."""
    rows = Judge(SEASON).expected[(lang, "visible", cid)].rows
    lit = lambda v: "NULL" if v is None else repr(v) if isinstance(v, (int, float)) else "'" + str(v).replace("'", "''") + "'"
    return " UNION ALL ".join("SELECT " + ", ".join(lit(v) for v in row) for row in rows)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock(SEASON.start_ms + DAY)


@pytest.fixture
def client(clock):
    settings = Settings(db_path=":memory:", database_url="", allowed_origins=["https://example.github.io"],
                        admin_token="secret")
    return TestClient(create_app(settings, clock))


def register(client, alias="Erick", school="Unisimón"):
    r = client.post("/api/players", json={"alias": alias, "school": school})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health_and_seasons(client):
    assert client.get("/api/health").json() == {"ok": True}
    data = client.get("/api/seasons").json()
    assert data["current"] == SID
    payload = client.get(f"/api/seasons/{SID}").json()
    assert payload["season"]["state"] == "active"
    assert len(payload["challenges"]) == len(SEASON.challenges)
    assert "solution" not in payload["challenges"][0]
    assert "CREATE TABLE habitantes" in payload["schema"]["es"]["sql"]


def test_unknown_season_is_404_in_the_requested_language(client):
    r = client.get("/api/seasons/nope", headers={"Accept-Language": "es-CO"})
    assert r.status_code == 404
    assert r.json() == {"detail": "Esa temporada no existe.", "code": "season_not_found"}


def test_full_play_flow(client):
    h = register(client)
    sol = SEASON.solutions["en"][1]
    r = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 1, "sql": sol, "lang": "en"}, headers=h).json()
    assert r["correct"] and r["new_solve"] and r["first_blood"] and r["points"] == 100
    assert "explanation" in r["review"]
    me = client.get(f"/api/seasons/{SID}/me", headers=h).json()
    assert me["solved"] == [1] and me["position"] == 1
    board = client.get(f"/api/seasons/{SID}/leaderboard").json()
    assert board["rows"][0]["alias"] == "Erick"
    stats = client.get(f"/api/seasons/{SID}/stats").json()
    assert stats["challenges"]["1"]["first_blood"] == "Erick"
    review = client.get(f"/api/seasons/{SID}/challenges/1/review?lang=es", headers=h).json()
    assert "FROM habitantes" in review["solution"]


def test_language_of_the_query_picks_the_database(client):
    h = register(client)
    es_sql = SEASON.solutions["es"][1]
    ok = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 1, "sql": es_sql, "lang": "es"}, headers=h).json()
    assert ok["correct"] and ok["message"] == "¡Correcto!"
    wrong_db = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 2, "sql": es_sql, "lang": "en"}, headers=h).json()
    assert wrong_db["error"]


def test_hidden_check_message(client):
    h = register(client)
    r = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 13, "sql": typed_in(13)}, headers=h).json()
    assert r["code"] == "hidden_mismatch" and r["message"].startswith("Right answer on this data")


def test_paid_hint_and_review_lock(client):
    h = register(client)
    assert client.post(f"/api/seasons/{SID}/hints", json={"challenge_id": 10}).status_code == 401
    hint = client.post(f"/api/seasons/{SID}/hints", json={"challenge_id": 10, "lang": "en"}, headers=h).json()
    assert hint["cost"] == 75
    locked = client.get(f"/api/seasons/{SID}/challenges/10/review", headers=h)
    assert locked.status_code == 403 and locked.json()["code"] == "review_locked"


def test_auth_errors(client):
    r = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 1, "sql": "SELECT 1"})
    assert r.status_code == 401 and r.json()["code"] == "need_auth"
    r = client.get(f"/api/seasons/{SID}/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json()["code"] == "bad_token"


def test_registration_validation(client):
    register(client, "Erick")
    assert client.post("/api/players", json={"alias": "erick"}).status_code == 409
    assert client.post("/api/players", json={"alias": "<script>"}).status_code == 422
    assert client.post("/api/players", json={}).status_code == 422  # FastAPI's own body validation


def test_teams_and_classes(client):
    ana, beto, teacher = register(client, "Ana"), register(client, "Beto"), register(client, "Profe")
    team = client.post("/api/teams", json={"name": "Null Pointers"}, headers=ana)
    assert team.status_code == 201
    code = team.json()["team"]["code"]
    joined = client.post("/api/teams/join", json={"code": code.lower()}, headers=beto).json()
    assert joined["team"]["members"] == ["Ana", "Beto"]
    client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 1, "sql": SEASON.solutions["en"][1]}, headers=beto)
    teams = client.get(f"/api/seasons/{SID}/leaderboard?kind=teams").json()["rows"]
    assert teams[0]["name"] == "Null Pointers" and teams[0]["points"] == 100
    assert client.post("/api/teams/leave", headers=beto).json() == {"team": None}

    cls = client.post("/api/classes", json={"name": "SQL 8A"}, headers=teacher).json()["class"]
    client.post("/api/classes/join", json={"code": cls["code"]}, headers=ana)
    view = client.get(f"/api/seasons/{SID}/classes/{cls['id']}", headers=teacher).json()
    assert view["progress"]["rows"][0]["alias"] == "Ana"
    assert "progress" not in client.get(f"/api/seasons/{SID}/classes/{cls['id']}", headers=ana).json()
    assert client.get(f"/api/seasons/{SID}/classes/{cls['id']}", headers=beto).status_code == 404
    assert client.post(f"/api/classes/{cls['id']}/leave", headers=ana).status_code == 200


def test_closed_season(client, clock):
    h = register(client)
    clock.now = SEASON.end_ms + DAY
    payload = client.get(f"/api/seasons/{SID}").json()
    assert payload["season"]["state"] == "closed" and "summary" in payload
    assert set(payload["challenges"][0]["solution"]) == {"en", "es"}
    r = client.post(f"/api/seasons/{SID}/submit", json={"challenge_id": 1, "sql": SEASON.solutions["en"][1]},
                    headers=h).json()
    assert r["correct"] and not r["new_solve"]
    assert client.post(f"/api/seasons/{SID}/hints", json={"challenge_id": 1}).json()["cost"] == 0


def test_admin_ban(client):
    h = register(client)
    assert client.post("/api/admin/players/Erick/ban", json={"banned": True},
                       headers={"X-Admin-Token": "wrong"}).status_code == 403
    assert client.post("/api/admin/players/Erick/ban", json={"banned": True},
                       headers={"X-Admin-Token": "secret"}).status_code == 200
    assert client.get(f"/api/seasons/{SID}/me", headers=h).status_code == 403


def test_cors_allows_the_site(client):
    r = client.options(f"/api/seasons/{SID}", headers={
        "Origin": "https://example.github.io", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "https://example.github.io"
