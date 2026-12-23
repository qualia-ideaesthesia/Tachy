"""Song metadata indexes built from the songlist and the server database."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from config import Config
from constants import get_difficulty_name
from database.connection import connect

# Values above this threshold indicate a legacy database storing CC * 10.
_LEGACY_SCALE_THRESHOLD = 20.0


@lru_cache(maxsize=1)
def load_songlist() -> dict[str, Any]:
    """Load and cache the songlist JSON."""

    path = Config.SONGLIST_PATH

    if path is None:
        raise RuntimeError("TACHY_SONGLIST_PATH is not configured")

    with open(path, "r", encoding="utf-8") as file:
        payload = json.load(file)

    if not isinstance(payload, dict):
        # A malformed songlist file is a runtime data problem.
        raise RuntimeError(f"Songlist is not a JSON object: {path}")  # noqa: TRY004

    return payload


@lru_cache(maxsize=1)
def build_song_index() -> dict[str, dict[str, Any]]:
    """Map song ID to its songlist entry."""

    songs = load_songlist().get("songs") or []

    if not isinstance(songs, list):
        return {}

    return {
        str(song["id"]): song
        for song in songs
        if isinstance(song, dict) and song.get("id")
    }


@lru_cache(maxsize=1)
def build_chart_level_index() -> dict[tuple[str, int], str]:
    """Map (song ID, difficulty) to the displayed level text."""

    index: dict[tuple[str, int], str] = {}

    songs = load_songlist().get("songs") or []

    if not isinstance(songs, list):
        return index

    for song in songs:
        if not isinstance(song, dict):
            continue

        song_id = song.get("id")

        if not song_id:
            continue

        for diff in song.get("difficulties", []):
            if not isinstance(diff, dict):
                continue

            difficulty = diff.get("ratingClass")

            if difficulty is None:
                continue

            try:
                difficulty = int(difficulty)
            except (TypeError, ValueError):
                continue

            rating = diff.get("rating", "N/A")
            text = f"{rating}+" if diff.get("ratingPlus", False) else str(rating)

            index[(str(song_id), difficulty)] = text

    return index


@lru_cache(maxsize=1)
def build_chart_constant_index() -> dict[tuple[str, int], float]:
    """Map (song ID, difficulty) to the chart constant.

    The server database historically stores constants multiplied by 10. The
    scale is detected from the whole table (any value above 20 implies the
    legacy format) and can be overridden with ``TACHY_CHART_CONSTANT_SCALE``.
    """

    with connect(read_only=True) as conn:
        rows = conn.execute("""
            SELECT
                song_id,
                rating_pst,
                rating_prs,
                rating_ftr,
                rating_byn,
                rating_etr
            FROM chart
            """).fetchall()

    parsed: list[tuple[str, list[float | None]]] = []
    all_values: list[float] = []

    for row in rows:
        song_id = row[0]

        if not song_id:
            continue

        values: list[float | None] = []

        for raw in row[1:]:
            if raw is None:
                values.append(None)
                continue

            try:
                value = float(raw)
            except (TypeError, ValueError):
                values.append(None)
                continue

            if value < 0:
                values.append(None)
                continue

            values.append(value)
            all_values.append(value)

        parsed.append((str(song_id), values))

    if not all_values:
        return {}

    if Config.CHART_CONSTANT_SCALE > 0:
        divisor = Config.CHART_CONSTANT_SCALE
    elif max(all_values) > _LEGACY_SCALE_THRESHOLD:
        divisor = 10.0
    else:
        divisor = 1.0

    index: dict[tuple[str, int], float] = {}

    for song_id, values in parsed:
        for difficulty, value in enumerate(values):
            if value is None:
                continue

            index[(song_id, difficulty)] = value / divisor

    return index


def _localized_terms(value: Any) -> tuple[str, ...]:
    """Collect every string in a localized songlist field."""

    terms: list[str] = []

    if isinstance(value, str):
        terms.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            if isinstance(item, str):
                terms.append(item)
            elif isinstance(item, list):
                terms.extend(entry for entry in item if isinstance(entry, str))

    return tuple(terms)


def _normalize_search_text(text: Any) -> str:
    return " ".join(str(text).casefold().split())


def _song_name(song: dict[str, Any]) -> str:
    title_localized = song.get("title_localized")

    if isinstance(title_localized, dict):
        for key in ("en", "ja", "ko"):
            value = title_localized.get(key)

            if isinstance(value, str) and value.strip():
                return value

        for value in title_localized.values():
            if isinstance(value, str) and value.strip():
                return value

    return str(song.get("id") or "Unknown")


@lru_cache(maxsize=1)
def build_song_search_index() -> tuple[dict[str, Any], ...]:
    """Return normalized, searchable song entries."""

    songs = load_songlist().get("songs") or []

    if not isinstance(songs, list):
        return ()

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    for song in songs:
        if not isinstance(song, dict):
            continue

        song_id = song.get("id")

        if not song_id:
            continue

        song_id = str(song_id)

        if song_id in seen:
            continue

        seen.add(song_id)

        title_terms = tuple(
            _normalize_search_text(term)
            for term in (
                _localized_terms(song.get("title_localized"))
                + _localized_terms(song.get("search_title"))
            )
            if term
        )
        artist_terms = tuple(
            _normalize_search_text(term)
            for term in (
                _localized_terms(song.get("artist"))
                + _localized_terms(song.get("search_artist"))
            )
            if term
        )

        entries.append(
            {
                "song_id": song_id,
                "song_name": _song_name(song),
                "artist": str(song.get("artist") or "Unknown"),
                "id_terms": (_normalize_search_text(song_id),),
                "title_terms": title_terms,
                "artist_terms": artist_terms,
                "hidden": bool(song.get("songlist_hidden", False)),
            }
        )

    return tuple(entries)


def _contains_word(blob: str, token: str) -> bool:
    """Return True when ``token`` occurs as a standalone word in ``blob``."""

    start = 0

    while True:
        index = blob.find(token, start)

        if index < 0:
            return False

        before = blob[index - 1] if index > 0 else " "
        end = index + len(token)
        after = blob[end] if end < len(blob) else " "

        if not before.isalnum() and not after.isalnum():
            return True

        start = index + 1


def _match_tier(query: str, entry: dict[str, Any]) -> int | None:
    """Return a relevance tier for a normalized query (lower is better)."""

    if query in entry["id_terms"] or query in entry["title_terms"]:
        return 0

    name_terms = entry["id_terms"] + entry["title_terms"]

    if any(term.startswith(query) for term in name_terms):
        return 1

    if any(query in term for term in entry["title_terms"]):
        return 2

    if any(term.startswith(query) for term in entry["artist_terms"]):
        return 3

    if any(query in term for term in entry["artist_terms"]):
        return 4

    tokens = query.split()

    if len(tokens) > 1:
        blob = " ".join(name_terms + entry["artist_terms"])

        if all(_contains_word(blob, token) for token in tokens):
            return 5

    return None


def search_songs(query: str, limit: int = 25) -> list[dict[str, str]]:
    """Search songs by title, localized title, artist, or song ID.

    Results are ranked exact match first, then prefix, substring, and artist
    matches. Hidden songlist entries are excluded.
    """

    normalized = _normalize_search_text(query or "")

    if not normalized or limit <= 0:
        return []

    matches: list[tuple[int, str, dict[str, Any]]] = []

    for entry in build_song_search_index():
        if entry["hidden"]:
            continue

        tier = _match_tier(normalized, entry)

        if tier is None:
            continue

        matches.append((tier, entry["song_name"].casefold(), entry))

    matches.sort(key=lambda item: (item[0], item[1], item[2]["song_id"]))

    return [
        {
            "song_id": entry["song_id"],
            "song_name": entry["song_name"],
            "artist": entry["artist"],
        }
        for _, _, entry in matches[:limit]
    ]


def get_song_detail(song_id: str) -> dict[str, Any] | None:
    """Return song-level metadata with every chart's difficulty details."""

    song_key = str(song_id)
    song = build_song_index().get(song_key)

    if not song:
        return None

    difficulties: list[dict[str, Any]] = []
    seen_difficulties: set[int] = set()

    for diff in song.get("difficulties") or []:
        if not isinstance(diff, dict):
            continue

        raw_difficulty = diff.get("ratingClass")

        try:
            difficulty = int(raw_difficulty)
        except (TypeError, ValueError):
            continue

        if difficulty in seen_difficulties:
            continue

        seen_difficulties.add(difficulty)

        difficulties.append(
            {
                "difficulty": difficulty,
                "difficulty_name": get_difficulty_name(difficulty),
                "display_level": get_chart_level(song_key, difficulty),
                "chart_constant": get_chart_constant(song_key, difficulty),
                "chart_designer": str(diff.get("chartDesigner") or ""),
                "rating": diff.get("rating"),
                "rating_plus": bool(diff.get("ratingPlus", False)),
            }
        )

    difficulties.sort(key=lambda item: item["difficulty"])

    bpm = song.get("bpm_base", song.get("bpm"))

    try:
        bpm = int(bpm)
    except (TypeError, ValueError):
        bpm = None

    return {
        "song_id": song_key,
        "song_name": _song_name(song),
        "artist": str(song.get("artist") or "Unknown"),
        "bpm": bpm,
        "version": str(song.get("version") or ""),
        "set": str(song.get("set") or ""),
        "side": song.get("side"),
        "date": song.get("date"),
        "difficulties": difficulties,
    }


def resolve_song(query: str) -> dict[str, Any] | None:
    """Resolve an exact song ID or title to its detail record."""

    normalized = _normalize_search_text(query or "")

    if not normalized:
        return None

    for entry in build_song_search_index():
        if normalized in entry["id_terms"] or normalized in entry["title_terms"]:
            return get_song_detail(entry["song_id"])

    return None


def get_chart_level(song_id: str, difficulty: int) -> str:
    """Return the display level text for a chart."""

    try:
        difficulty = int(difficulty)
    except (TypeError, ValueError):
        return "N/A"

    return build_chart_level_index().get((str(song_id), difficulty), "N/A")


def get_chart_constant(song_id: str, difficulty: int) -> float | None:
    """Return the chart constant for a chart, if known."""

    try:
        difficulty = int(difficulty)
    except (TypeError, ValueError):
        return None

    return build_chart_constant_index().get((str(song_id), difficulty))


def get_song_chart(song_id: str, difficulty: int) -> dict[str, Any] | None:
    """Return metadata for a specific chart."""

    song_key = str(song_id)
    song = build_song_index().get(song_key)

    if not song:
        return None

    try:
        difficulty = int(difficulty)
    except (TypeError, ValueError):
        return None

    for diff in song.get("difficulties", []):
        if not isinstance(diff, dict):
            continue

        if diff.get("ratingClass") != difficulty:
            continue

        title_localized = song.get("title_localized")

        if not isinstance(title_localized, dict):
            title_localized = {}

        return {
            "song_id": song_key,
            "song_name": title_localized.get("en", song.get("id", "Unknown")),
            "artist": song.get("artist") or "Unknown",
            "difficulty": difficulty,
            "difficulty_name": get_difficulty_name(difficulty),
            "chart_constant": get_chart_constant(song_key, difficulty),
            "display_level": get_chart_level(song_key, difficulty),
            "rating": diff.get("rating"),
            "rating_plus": bool(diff.get("ratingPlus", False)),
            "chart_designer": diff.get("chartDesigner", ""),
        }

    return None


def clear_metadata_cache() -> None:
    """Drop cached song metadata (e.g. after updating the songlist)."""

    load_songlist.cache_clear()
    build_song_index.cache_clear()
    build_song_search_index.cache_clear()
    build_chart_level_index.cache_clear()
    build_chart_constant_index.cache_clear()
