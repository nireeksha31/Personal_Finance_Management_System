"""SQLite connection management and initialization helpers."""

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from flask import Flask, current_app, g

SCHEMA_PATH = Path(__file__).resolve().parent / "Schema.sql"


def _connect(db_path: str) -> sqlite3.Connection:
    """Create a configured SQLite connection."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return a per-request SQLite connection stored on Flask's g object."""
    if "db" not in g:
        g.db = _connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(exception: Optional[BaseException] = None) -> None:
    """Close the per-request database connection if open."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path: Optional[str] = None, seed: bool = True) -> None:
    """Initialize schema and seed baseline records idempotently."""
    target = db_path or current_app.config["DATABASE_PATH"]
    conn = _connect(target)
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        conn.commit()
        if seed:
            from database.seed import seed_defaults

            seed_defaults(conn)
            conn.commit()
    finally:
        conn.close()


def init_app(app: Flask) -> None:
    """Register database teardown hook and ensure DB exists."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db(app.config["DATABASE_PATH"], seed=True)


def query_all(sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
    """Execute a SELECT query and return all rows."""
    cur = get_db().execute(sql, tuple(params))
    return cur.fetchall()


def query_one(sql: str, params: Iterable[Any] = ()) -> Optional[sqlite3.Row]:
    """Execute a SELECT query and return the first row or None."""
    cur = get_db().execute(sql, tuple(params))
    return cur.fetchone()


def execute(sql: str, params: Iterable[Any] = (), commit: bool = True) -> int:
    """Execute an INSERT/UPDATE/DELETE statement and return lastrowid."""
    db = get_db()
    cur = db.execute(sql, tuple(params))
    if commit:
        db.commit()
    return int(cur.lastrowid or 0)
