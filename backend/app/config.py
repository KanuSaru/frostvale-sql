"""Settings read from environment variables (on Render: the service's Environment tab)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    value = os.getenv(name, "").strip()
    return value or default


def _int(name: str, default: int) -> int:
    return int(_env(name, str(default)))


@dataclass
class Settings:
    # Content
    seasons_dir: str = field(default_factory=lambda: _env("SEASONS_DIR", str(BACKEND_DIR / "seasons")))
    secrets_dir: str = field(default_factory=lambda: _env("SECRETS_DIR", str(BACKEND_DIR / "private")))
    season_secrets: str = field(default_factory=lambda: os.getenv("SEASON_SECRETS", ""))
    # Storage: Postgres when DATABASE_URL is set, otherwise a SQLite file
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", "").strip())
    db_path: str = field(default_factory=lambda: _env("DB_PATH", str(BACKEND_DIR / "frostvale.db")))
    # Web
    allowed_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in _env("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
    )
    admin_token: str = field(default_factory=lambda: os.getenv("ADMIN_TOKEN", ""))
    # How many proxies in front of the app append to X-Forwarded-For (Render: 1).
    # The client IP is the entry the outermost trusted proxy added, counted from the right;
    # 0 ignores the header and uses the socket peer.
    trusted_proxy_hops: int = field(default_factory=lambda: max(0, _int("TRUSTED_PROXY_HOPS", 1)))
    # Rules and limits
    team_max_size: int = field(default_factory=lambda: _int("TEAM_MAX_SIZE", 4))
    submits_per_minute: int = field(default_factory=lambda: _int("SUBMITS_PER_MINUTE", 15))
    registrations_per_hour: int = field(default_factory=lambda: _int("REGISTRATIONS_PER_HOUR", 5))
    group_actions_per_hour: int = field(default_factory=lambda: _int("GROUP_ACTIONS_PER_HOUR", 20))
