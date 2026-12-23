"""Arcaea server API client."""

from __future__ import annotations

import logging
import threading
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import Config
from constants import RECENT_COUNT, RECORD_COUNT, get_difficulty_name

from .metadata import get_chart_constant, get_chart_level, get_song_chart

logger = logging.getLogger(__name__)

_thread_state = threading.local()


def _get_session() -> requests.Session:
    """Return a per-thread requests session with retries configured."""

    session = getattr(_thread_state, "session", None)

    if session is not None:
        return session

    retry = Retry(
        total=Config.API_RETRIES,
        connect=Config.API_RETRIES,
        read=Config.API_RETRIES,
        status=Config.API_RETRIES,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )

    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=4,
        pool_maxsize=8,
    )

    session = requests.Session()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    _thread_state.session = session

    return session


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _get_json(path: str) -> dict[str, Any]:
    """Request and validate a JSON response from the Arcaea API."""

    base_url = Config.SERVER_URL

    if not base_url:
        raise RuntimeError("TACHY_SERVER_URL is not configured")

    url = f"{base_url.rstrip('/')}/api/v1/{path.lstrip('/')}"

    response = _get_session().get(
        url,
        headers={"Token": Config.API_TOKEN},
        timeout=Config.API_TIMEOUT,
    )

    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Arcaea API returned invalid JSON") from exc

    if not isinstance(payload, dict):
        # A malformed server response is not a caller type error.
        raise RuntimeError("Arcaea API returned an unexpected payload")  # noqa: TRY004

    if payload.get("code", 0) != 0:
        raise RuntimeError(
            "Arcaea API returned code "
            f"{payload.get('code')}: "
            f"{payload.get('msg', '')}"
        )

    return payload


def fetch_user_brief(user_id: int) -> dict[str, Any]:
    """Fetch the user's profile and current PTT."""

    payload = _get_json(f"users/{user_id}/brief")
    data = payload.get("data") or {}

    return {
        "user_id": _coerce_int(data.get("user_id"), user_id),
        "name": str(data.get("name") or "Unknown"),
        "rating_ptt": _coerce_float(data.get("rating_ptt"), 0.0),
        "is_hide_rating": bool(data.get("is_hide_rating", False)),
    }


def _normalize_record(
    item: dict[str, Any],
    include_best_clear: bool = False,
) -> dict[str, Any]:
    """Normalize an API play record for internal use."""

    song_id = str(item.get("song_id") or "Unknown")
    difficulty = _coerce_int(item.get("difficulty"), 0)
    chart = get_song_chart(song_id, difficulty)
    play_rating = round(_coerce_float(item.get("rating"), 0.0), 5)

    if chart:
        display_level = chart.get("display_level", "N/A")
        chart_constant = chart.get("chart_constant")
        chart_designer = chart.get("chart_designer", "")
    else:
        display_level = get_chart_level(song_id, difficulty)
        chart_constant = get_chart_constant(song_id, difficulty)
        chart_designer = ""

    result = {
        "song_id": song_id,
        "song_name": str(
            item.get("song_name") or (chart or {}).get("song_name") or "Unknown"
        ),
        "artist": str(item.get("artist") or (chart or {}).get("artist") or "Unknown"),
        "difficulty": difficulty,
        "difficulty_name": get_difficulty_name(difficulty),
        "display_level": display_level,
        "chart_constant": chart_constant,
        "chart_designer": chart_designer,
        "score": _coerce_int(item.get("score"), 0),
        "rating": play_rating,
        "play_rating": play_rating,
        "clear_type": item.get("clear_type"),
        "miss_count": _coerce_int(item.get("miss_count"), 0),
        "near_count": _coerce_int(item.get("near_count"), 0),
        "perfect_count": _coerce_int(item.get("perfect_count"), 0),
        "shiny_perfect_count": _coerce_int(item.get("shiny_perfect_count"), 0),
        "modifier": item.get("modifier", 0),
        "health": item.get("health"),
        "time_played": _coerce_int(item.get("time_played"), 0),
    }

    if include_best_clear:
        result["best_clear_type"] = item.get("best_clear_type")

    return result


def fetch_user_b50(
    user_id: int,
    limit: int = RECORD_COUNT,
) -> dict[str, Any]:
    """Fetch and normalize the user's Best 50."""

    payload = _get_json(f"users/{user_id}/b{limit}")
    data = payload.get("data") or {}
    raw_items = data.get("data") or []

    if not isinstance(raw_items, list):
        raw_items = []

    return {
        "user_id": _coerce_int(data.get("user_id"), user_id),
        "b50_ptt": _coerce_float(data.get("b50_ptt"), 0.0),
        "data": [
            _normalize_record(item, include_best_clear=True)
            for item in raw_items[:limit]
            if isinstance(item, dict)
        ],
    }


def fetch_user_r30(user_id: int) -> dict[str, Any]:
    """Fetch and normalize the user's Recent 30."""

    payload = _get_json(f"users/{user_id}/r30")
    data = payload.get("data") or {}
    raw_items = data.get("data") or []

    if not isinstance(raw_items, list):
        raw_items = []

    return {
        "user_id": _coerce_int(data.get("user_id"), user_id),
        "r10_ptt": _coerce_float(data.get("r10_ptt"), 0.0),
        "data": [
            _normalize_record(item)
            for item in raw_items[:RECENT_COUNT]
            if isinstance(item, dict)
        ],
    }


def fetch_user_best(
    user_id: int,
    limit: int = RECORD_COUNT,
) -> list[dict[str, Any]]:
    """Return Best 50 records for the b50 command."""

    return fetch_user_b50(user_id, limit)["data"]
