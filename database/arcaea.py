"""Access to the Arcaea server database."""

from __future__ import annotations

from typing import Any

from constants import MAX_MEMORY

from .connection import connect


def get_visual_profile(arcaea_user_id: int) -> dict[str, Any] | None:
    """Return the user-row fields that drive B50 visual personalisation.

    Missing rows yield ``None`` so callers can fall back to defaults.
    """

    with connect(read_only=True) as conn:
        row = conn.execute(
            """
            SELECT character_id, custom_banner, current_map
            FROM user
            WHERE user_id = ?
            """,
            (int(arcaea_user_id),),
        ).fetchone()

    if row is None:
        return None

    return {
        "character_id": row[0],
        "custom_banner": row[1],
        "current_map": row[2],
    }


def get_user_id(name: str) -> int | None:
    """Resolve an Arcaea username to a user ID.

    Exact matches are preferred; a case-insensitive lookup is used as a
    fallback. Multiple matches resolve deterministically to the lowest ID.
    """

    username = (name or "").strip()

    if not username:
        return None

    with connect(read_only=True) as conn:
        row = conn.execute(
            """
            SELECT user_id FROM user
            WHERE name = ?
            ORDER BY user_id
            LIMIT 1
            """,
            (username,),
        ).fetchone()

        if row is None:
            row = conn.execute(
                """
                SELECT user_id FROM user
                WHERE name = ? COLLATE NOCASE
                ORDER BY user_id
                LIMIT 1
                """,
                (username,),
            ).fetchone()

        return int(row[0]) if row else None


def set_user_memory(arcaea_user_id: int, memory: int) -> bool:
    """Set the ``ticket`` (memory) value of an Arcaea account.

    Returns False when the user does not exist.
    """

    if isinstance(memory, bool) or not isinstance(memory, int):
        # Kept as ValueError to match the public validation contract.
        raise ValueError("Memory value must be an integer.")  # noqa: TRY004

    if not 0 < memory <= MAX_MEMORY:
        raise ValueError(f"Memory value must be between 1 and {MAX_MEMORY:,}.")

    with connect(write=True) as conn:
        cursor = conn.execute(
            "UPDATE user SET ticket = ? WHERE user_id = ?",
            (memory, int(arcaea_user_id)),
        )

        return cursor.rowcount > 0
