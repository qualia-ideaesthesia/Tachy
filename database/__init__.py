"""Database access layer for Tachy."""

from database.arcaea import get_user_id, get_visual_profile, set_user_memory
from database.connection import DatabaseError, connect
from database.link import (
    get_linked_user_id,
    get_linked_username,
    init_link_table,
    link_user,
    unlink_user,
)

__all__ = [
    "DatabaseError",
    "connect",
    "get_linked_user_id",
    "get_linked_username",
    "get_user_id",
    "get_visual_profile",
    "init_link_table",
    "link_user",
    "set_user_memory",
    "unlink_user",
]
