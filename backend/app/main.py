"""Frostvale API: HTTP routes over the game rules in service.py.

Every route is a thin wrapper; the logic and its tests live in service.py.
Interactive docs are served at /docs.
"""
from typing import Optional

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import Settings
from .i18n import pick_lang, t
from .service import ApiError, Game, build_game


class RegisterIn(BaseModel):
    alias: str = Field(min_length=1, max_length=40)
    school: str = Field(default="", max_length=80)


class SubmitIn(BaseModel):
    challenge_id: int
    sql: str = Field(max_length=5000)
    lang: Optional[str] = Field(default=None, description="Which database the query was written for: en or es.")


class HintIn(BaseModel):
    challenge_id: int
    lang: Optional[str] = None


class NameIn(BaseModel):
    name: str = Field(max_length=80)


class CodeIn(BaseModel):
    code: str = Field(max_length=20)


class BanIn(BaseModel):
    banned: bool = True


def client_ip(request: Request) -> str:
    """The client IP for rate limits, as seen by the trusted proxies in front of the app.

    Each proxy appends the address it received the request from to X-Forwarded-For, so
    only the last TRUSTED_PROXY_HOPS entries can be trusted; anything to their left is
    whatever the client chose to send. With TRUSTED_PROXY_HOPS proxies, the client is the
    entry the outermost one added: entries[-hops]. Falls back to the socket peer when the
    header is missing or shorter than expected, and when hops is 0.
    """
    peer = request.client.host if request.client else "?"
    hops = max(0, request.app.state.settings.trusted_proxy_hops)
    if hops == 0:
        return peer
    header = ",".join(request.headers.getlist("x-forwarded-for"))
    entries = [e.strip() for e in header.split(",")] if header.strip() else []
    if len(entries) < hops:
        return peer
    return entries[-hops] or peer


def create_app(settings: Optional[Settings] = None, clock=None, game: Optional[Game] = None) -> FastAPI:
    settings = settings or Settings()
    game = game or build_game(settings, clock)

    app = FastAPI(title="Frostvale SQL", version="2.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Accept-Language", "X-Admin-Token"],
    )
    app.state.game = game
    app.state.settings = settings

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        lang = pick_lang(request.query_params.get("lang"), request.headers.get("accept-language"))
        return JSONResponse({"detail": t(exc.code, lang, **exc.params), "code": exc.code}, status_code=exc.status)

    def lang_dep(lang: Optional[str] = Query(default=None), accept_language: Optional[str] = Header(default=None)) -> str:
        return pick_lang(lang, accept_language)

    def player_dep(authorization: str = Header(default="")) -> dict:
        return game.authenticate(authorization)

    def optional_player(authorization: str = Header(default="")) -> Optional[dict]:
        return game.authenticate(authorization) if authorization else None

    # ---- seasons -----------------------------------------------------------
    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/seasons")
    def seasons():
        return game.seasons_list()

    @app.get("/api/seasons/{sid}")
    def season(sid: str):
        return game.season_payload(sid)

    @app.get("/api/seasons/{sid}/stats")
    def stats(sid: str):
        return game.stats(sid)

    @app.get("/api/seasons/{sid}/leaderboard")
    def leaderboard(sid: str, kind: str = "players"):
        return game.leaderboard(sid, kind)

    @app.get("/api/seasons/{sid}/me")
    def me(sid: str, player: dict = Depends(player_dep)):
        return game.me(player, sid)

    @app.post("/api/seasons/{sid}/submit")
    def submit(sid: str, body: SubmitIn, player: dict = Depends(player_dep), lang: str = Depends(lang_dep)):
        return game.submit(player, sid, body.challenge_id, body.sql, body.lang or lang)

    @app.post("/api/seasons/{sid}/hints")
    def hint(sid: str, body: HintIn, player: Optional[dict] = Depends(optional_player), lang: str = Depends(lang_dep)):
        return game.unlock_hint(player, sid, body.challenge_id, body.lang or lang)

    @app.get("/api/seasons/{sid}/challenges/{cid}/review")
    def review(sid: str, cid: int, player: Optional[dict] = Depends(optional_player), lang: str = Depends(lang_dep)):
        return game.review(player, sid, cid, lang)

    @app.get("/api/seasons/{sid}/classes/{class_id}")
    def class_view(sid: str, class_id: int, player: dict = Depends(player_dep)):
        return game.class_view(player, class_id, sid)

    # ---- players, teams and classes ----------------------------------------------
    @app.post("/api/players", status_code=201)
    def register(body: RegisterIn, request: Request):
        return game.register(body.alias, body.school, client_ip(request))

    @app.post("/api/teams", status_code=201)
    def create_team(body: NameIn, player: dict = Depends(player_dep)):
        return game.create_team(player, body.name)

    @app.post("/api/teams/join")
    def join_team(body: CodeIn, player: dict = Depends(player_dep)):
        return game.join_team(player, body.code)

    @app.post("/api/teams/leave")
    def leave_team(player: dict = Depends(player_dep)):
        return game.leave_team(player)

    @app.post("/api/classes", status_code=201)
    def create_class(body: NameIn, player: dict = Depends(player_dep)):
        return game.create_class(player, body.name)

    @app.post("/api/classes/join")
    def join_class(body: CodeIn, player: dict = Depends(player_dep)):
        return game.join_class(player, body.code)

    @app.post("/api/classes/{class_id}/leave")
    def leave_class(class_id: int, player: dict = Depends(player_dep)):
        return game.leave_class(player, class_id)

    # ---- moderation ------------------------------------------------------------------
    @app.post("/api/admin/players/{alias}/ban")
    def ban(alias: str, body: BanIn, x_admin_token: str = Header(default="")):
        return game.ban(x_admin_token, alias, body.banned)

    return app


app = create_app()
