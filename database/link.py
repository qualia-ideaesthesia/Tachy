"""Discord account <-> Arcaea account link storage."""

from __future__ import annotations

from pathlib import Path

from config import Config

from .connection import connect


def _link_db_path() -> Path:
    path = Config.LINK_DB_PATH

    if path is None:
        raise RuntimeError("TACHY_LINK_DB_PATH is not configured")

    return Path(path)


def init_link_table() -> None:
    """Create the local link table if it does not exist yet."""

    path = _link_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    with connect(path, write=True) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS discord_link (
                discord_user_id TEXT PRIMARY KEY,
                arcaea_username TEXT NOT NULL,
                arcaea_user_id INTEGER NOT NULL
            )
            """)


def link_user(
    discord_user_id: int | str,
    arcaea_username: str,
    arcaea_user_id: int,
) -> None:
    """Create or replace the link for a Discord user."""

    username = (arcaea_username or "").strip()

    if not username:
        raise ValueError("Arcaea username must not be empty")

    with connect(_link_db_path(), write=True) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO discord_link
            (discord_user_id, arcaea_username, arcaea_user_id)
            VALUES (?, ?, ?)
            """,
            (
                str(discord_user_id),
                username,
                int(arcaea_user_id),
            ),
        )


def get_linked_user_id(discord_user_id: int | str) -> int | None:
    """Return the Arcaea user ID linked to a Discord user."""

    with connect(_link_db_path(), read_only=True) as conn:
        row = conn.execute(
            """
            SELECT arcaea_user_id
            FROM discord_link
            WHERE discord_user_id = ?
            """,
            (str(discord_user_id),),
        ).fetchone()

        return int(row[0]) if row else None


def get_linked_username(discord_user_id: int | str) -> str | None:
    """Return the stored Arcaea username for a Discord user."""

    with connect(_link_db_path(), read_only=True) as conn:
        row = conn.execute(
            """
            SELECT arcaea_username
            FROM discord_link
            WHERE discord_user_id = ?
            """,
            (str(discord_user_id),),
        ).fetchone()

        return row[0] if row else None


def unlink_user(discord_user_id: int | str) -> bool:
    """Remove a link. Returns True when a row was deleted."""

    with connect(_link_db_path(), write=True) as conn:
        cursor = conn.execute(
            "DELETE FROM discord_link WHERE discord_user_id = ?",
            (str(discord_user_id),),
        )
        return cursor.rowcount > 0
