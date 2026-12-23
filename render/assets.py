"""Cached render assets: album covers, fonts, and difficulty colors."""

from __future__ import annotations

import os
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from config import Config


def resampling_filter() -> Any:
    """Return the LANCZOS resampling filter across Pillow versions."""

    return getattr(Image, "Resampling", Image).LANCZOS


@lru_cache(maxsize=1)
def build_jacket_index() -> dict[str, str]:
    """Map normalized song IDs to album cover file paths."""

    index: dict[str, str] = {}
    jacket_path = Config.JACKET_PATH

    if not jacket_path or not os.path.isdir(jacket_path):
        return index

    for folder in sorted(os.listdir(jacket_path)):
        folder_path = os.path.join(jacket_path, folder)

        if not os.path.isdir(folder_path):
            continue

        normalized = folder[3:] if folder.lower().startswith("dl_") else folder

        for filename in ("1080_base.jpg", "base.jpg"):
            full_path = os.path.join(folder_path, filename)

            if os.path.exists(full_path):
                index.setdefault(normalized.lower(), full_path)
                break

    return index


def get_album_cover(song_id: str) -> str | None:
    """Return the album cover path for a song, if available."""

    return build_jacket_index().get(str(song_id).lower())


@cache
def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load and cache the configured font at a given size."""

    try:
        return ImageFont.truetype(str(Config.FONT_PATH), size)
    except Exception:  # noqa: BLE001 - fall back to PIL's default font
        return ImageFont.load_default()


@cache
def get_name_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load and cache the light display font used for player names."""

    path = Path(str(Config.FONT_PATH)).with_name("GeosansLight.ttf")
    try:
        return ImageFont.truetype(str(path), size)
    except Exception:  # noqa: BLE001 - fall back to the configured font
        return get_font(size)


@cache
def get_difficulty_color(difficulty_class: int) -> tuple[int, int, int]:
    """Return the configured color for a difficulty class."""

    return Config.RATING_CLASS_COLORS.get(difficulty_class, (255, 255, 255))


def clear_asset_cache() -> None:
    """Drop cached assets (e.g. after changing asset paths)."""

    build_jacket_index.cache_clear()
    get_font.cache_clear()
    get_name_font.cache_clear()
    get_difficulty_color.cache_clear()
