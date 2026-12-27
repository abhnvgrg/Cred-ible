"""Connections to the account database.

Postgres is used when DATABASE_URL names one. Otherwise accounts live in a local SQLite file,
which suits development but is lost on hosts that do not keep local files.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

IntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)

_POSTGRES_SCHEMES = ("postgres://", "postgresql://")
_SQLITE_SCHEME = "sqlite:///"
_DEFAULT_SQLITE_PATH = Path(__file__).resolve().parents[1] / "data" / "auth.sqlite3"

_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


class Connection:
    """Runs the same `?`-style SQL on SQLite and Postgres."""

    def __init__(self, raw: sqlite3.Connection | psycopg.Connection, placeholder: str) -> None:
        self._raw = raw
        self._placeholder = placeholder

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        return self._raw.execute(sql.replace("?", self._placeholder), params)

    def create_schema(self, schema: str) -> None:
        for statement in schema.split(";"):
            if statement.strip():
                self._raw.execute(statement)


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def uses_postgres() -> bool:
    return _database_url().startswith(_POSTGRES_SCHEMES)


def _sqlite_path() -> str:
    direct = os.environ.get("CREDIBLE_DB_PATH")
    if direct:
        return direct

    url = _database_url()
    if not url:
        return str(_DEFAULT_SQLITE_PATH)
    if url.startswith(_SQLITE_SCHEME):
        return url[len(_SQLITE_SCHEME):]
    raise RuntimeError("DATABASE_URL must start with postgresql://, postgres:// or sqlite:///.")


def _postgres_pool() -> ConnectionPool:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(
                _database_url(),
                min_size=0,
                max_size=5,
                timeout=15,
                # Hosted databases close idle connections, so each one is checked before use.
                check=ConnectionPool.check_connection,
                # Prepared statements break behind transaction poolers, which many hosts use.
                kwargs={"row_factory": dict_row, "prepare_threshold": None},
                open=True,
            )
        return _pool


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def _sqlite_connection() -> Iterator[Connection]:
    path = _sqlite_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        yield Connection(conn, "?")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def connect() -> Iterator[Connection]:
    """Open a transaction that commits on success and rolls back on error."""
    if uses_postgres():
        with _postgres_pool().connection() as conn:
            yield Connection(conn, "%s")
    else:
        with _sqlite_connection() as connection:
            yield connection
