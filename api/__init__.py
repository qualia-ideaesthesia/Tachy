"""Public API surface for Arcaea data access."""

from api.client import (
    fetch_user_b50,
    fetch_user_best,
    fetch_user_brief,
    fetch_user_r30,
)
from api.metadata import (
    build_chart_constant_index,
    build_chart_level_index,
    build_song_index,
    build_song_search_index,
    clear_metadata_cache,
    get_chart_constant,
    get_chart_level,
    get_song_chart,
    get_song_detail,
    load_songlist,
    resolve_song,
    search_songs,
)
from constants import (
    DIFFICULTY_IDS,
    DIFFICULTY_NAMES,
    RECENT_COUNT,
    RECORD_COUNT,
    get_difficulty_name,
)

__all__ = [
    "DIFFICULTY_IDS",
    "DIFFICULTY_NAMES",
    "RECENT_COUNT",
    "RECORD_COUNT",
    "build_chart_constant_index",
    "build_chart_level_index",
    "build_song_index",
    "build_song_search_index",
    "clear_metadata_cache",
    "fetch_user_b50",
    "fetch_user_best",
    "fetch_user_brief",
    "fetch_user_r30",
    "get_chart_constant",
    "get_chart_level",
    "get_difficulty_name",
    "get_song_chart",
    "get_song_detail",
    "load_songlist",
    "resolve_song",
    "search_songs",
]
