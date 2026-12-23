"""Per-user visual kit resolution from Arcaea database rows.

A "visual kit" is the trio of image assets that personalise a B50 poster:
the partner icon shown as the header avatar, the player banner ribbon and the
background plate. Every path resolves against copied project assets under
``files/`` so rendering never depends on the source asset tree.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

FILES_DIR = Path(__file__).resolve().parent.parent / "files"
CHAR_ICON_DIR = FILES_DIR / "char_icons"
WORLD_BG_DIR = FILES_DIR / "world_bg"
BANNER_DIR = FILES_DIR / "banners"
# Fallbacks used when a user row or asset cannot be resolved.
DEFAULT_BANNER = FILES_DIR / "banners" / "course_banner_1.png"
DEFAULT_AVATAR = CHAR_ICON_DIR / "unknown_icon.png"

# Curated current_map -> world background index (files/world_bg/<n>_b.jpg).
# Maps missing from this table fall back to a stable hash pick.
WORLD_BG_MAP: dict[str, int] = {}


def _world_bg_path(map_id: str | None) -> Path:
    """Resolve a world background plate for the user's current map."""

    if map_id:
        index = WORLD_BG_MAP.get(map_id)
        if index is None:
            digest = hashlib.sha1(str(map_id).encode("utf-8")).hexdigest()
            index = int(digest, 16) % 11
        candidate = WORLD_BG_DIR / f"{index}_b.jpg"
        if candidate.exists():
            return candidate

    return WORLD_BG_DIR / "0_b.jpg"


def resolve_visual_kit(user: dict[str, Any] | None) -> dict[str, Path]:
    """Return {icon, banner, background} paths for one user row."""

    user = user or {}

    character_id = user.get("character_id")
    icon = DEFAULT_AVATAR
    if character_id is not None:
        candidate = CHAR_ICON_DIR / f"{character_id}_icon.png"
        if candidate.exists():
            icon = candidate

    banner_name = str(user.get("custom_banner") or "").strip()
    banner = DEFAULT_BANNER
    if banner_name and banner_name != "hidden":
        candidate = BANNER_DIR / f"{banner_name}.png"
        if candidate.exists():
            banner = candidate

    return {
        "icon": icon,
        "banner": banner,
        "background": _world_bg_path(user.get("current_map")),
    }