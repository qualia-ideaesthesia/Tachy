"""SQLite helpers shared by the repositories."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from config import Config


class DatabaseError(RuntimeError):
    """Raised when a database path is not configured."""


@contextmanager
def connect(
    db_path: str | Path | None = None,
    *,
    write: bool = False,
    read_only: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection and close it afterwards.

    Read connections never commit; write connections commit on success and
    roll back on failure. ``read_only`` opens the database in SQLite's
    read-only mode and fails if the file does not exist.
    """

    if write and read_only:
        raise ValueError("A connection cannot be both writable and read-only")

    path = db_path if db_path is not None else Config.DB_PATH

    if path is None or str(path) == "":
        raise DatabaseError(
            "No database path configured (set TACHY_DB_PATH or TACHY_LINK_DB_PATH)"
        )

    if read_only:
        uri = Path(path).expanduser().resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(
            uri,
            uri=True,
            timeout=Config.SQLITE_TIMEOUT,
        )
    else:
        conn = sqlite3.connect(str(path), timeout=Config.SQLITE_TIMEOUT)

    try:
        yield conn

        if write:
            conn.commit()
    except Exception:
        if write:
            conn.rollback()
        raise
    finally:
        conn.close()
