"""A small database layer that speaks SQLite or Postgres.

SQLite (one file, one instance) is the default. Set DATABASE_URL to a
postgres:// URL to share one database between several API instances.

All SQL in store.py is written once, with ? placeholders and syntax both
engines accept (ON CONFLICT, RETURNING, window functions).
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path


class Database:
    dialect = ""
    IntegrityError: type[Exception] = Exception

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        raise NotImplementedError

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> int:
        raise NotImplementedError

    def tx(self):
        """Context manager: a transaction exposing query/one/execute. Transactions run one at a time,
        so a count-then-insert inside one cannot race another (team size, rate limits)."""
        raise NotImplementedError

    def close(self) -> None:
        pass


class _SqliteTx:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def query(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()] if cur.description else []

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        return self.conn.execute(sql, params).rowcount


class SqliteDatabase(Database):
    dialect = "sqlite"
    IntegrityError = sqlite3.IntegrityError

    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            if path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        self._tx = _SqliteTx(self._conn)

    def query(self, sql, params=()):
        with self._lock:
            return self._tx.query(sql, params)

    def execute(self, sql, params=()):
        with self._lock:
            return self._tx.execute(sql, params)

    def executescript(self, sql: str) -> None:
        with self._lock:
            self._conn.executescript(sql)

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def tx(self):
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._tx
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")


def _pg(sql: str) -> str:
    # store.py never puts ? or % inside string literals, so this swap is safe.
    return sql.replace("%", "%%").replace("?", "%s")


class _PostgresTx:
    def __init__(self, conn):
        self.conn = conn

    def query(self, sql, params=()):
        cur = self.conn.execute(_pg(sql), params)
        return list(cur.fetchall()) if cur.description else []

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        return self.conn.execute(_pg(sql), params).rowcount


_TX_LOCK = 0x46524F53  # arbitrary app-wide advisory lock key


class PostgresDatabase(Database):
    dialect = "postgres"

    def __init__(self, url: str, max_size: int = 10):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self.IntegrityError = psycopg.IntegrityError
        # check: hosted Postgres (Neon) drops idle connections when it suspends, so test each one before use.
        self._pool = ConnectionPool(url, min_size=1, max_size=max_size, kwargs={"row_factory": dict_row},
                                    check=ConnectionPool.check_connection, open=True)

    def query(self, sql, params=()):
        with self._pool.connection() as conn:
            return _PostgresTx(conn).query(sql, params)

    def execute(self, sql, params=()):
        with self._pool.connection() as conn:
            return _PostgresTx(conn).execute(sql, params)

    def executescript(self, sql: str) -> None:
        with self._pool.connection() as conn:
            for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
                conn.execute(stmt)

    def close(self) -> None:
        self._pool.close()

    @contextmanager
    def tx(self):
        with self._pool.connection() as conn:
            with conn.transaction():
                # same contract as SQLite's BEGIN IMMEDIATE: one writing transaction at a time, across instances
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_TX_LOCK,))
                yield _PostgresTx(conn)


def connect(database_url: str, sqlite_path: str) -> Database:
    if database_url.startswith(("postgres://", "postgresql://")):
        return PostgresDatabase(database_url)
    return SqliteDatabase(sqlite_path)
