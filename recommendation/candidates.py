"""Chart catalog and candidate pool construction."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from random import Random
from typing import Any

from api import get_song_chart, load_songlist
from config import Config

# Tiers are ordered by window width first, played-status second: the narrowest
# window is preferred, and already-played charts are only admitted within the
# same window when not-played charts cannot fill the bucket. This keeps the
# candidate pool centred on the target CC instead of drifting to far charts.
CANDIDATE_TIERS: tuple[tuple[float, bool], ...] = (
    (0.35, True),
    (0.35, False),
    (0.60, True),
    (0.60, False),
    (1.00, True),
    (1.00, False),
)

BUCKETS = ("warmup", "base", "challenge")

# Bonus added to a candidate whose artist was not played recently. This is the
# only preference term: recency/repetition no longer reduce a candidate's score.
ARTIST_NOVELTY_BONUS = 1.0

# Distance penalty per chart-constant unit. A slope of 4 keeps a usable score
# gradient out to a distance of 1.0 (a slope of 8 collapsed everything past 0.5
# to zero, which let far charts tie and get picked at random).
DISTANCE_PENALTY = 4.0


def chart_sort_key(chart: dict[str, Any]) -> tuple[float, str, int]:
    try:
        difficulty = int(chart.get("difficulty", -1))
    except (TypeError, ValueError):
        difficulty = -1

    try:
        chart_constant = float(chart.get("chart_constant") or -1)
    except (TypeError, ValueError):
        chart_constant = -1.0

    return (
        chart_constant,
        str(chart.get("song_id", "")),
        difficulty,
    )


def _chart_key(record: dict[str, Any]) -> tuple[str, int] | None:
    song_id = record.get("song_id")

    if not song_id:
        return None

    try:
        difficulty = int(record.get("difficulty", -1))
    except (TypeError, ValueError):
        return None

    return str(song_id), difficulty


@lru_cache(maxsize=1)
def build_chart_catalog() -> tuple[dict[str, Any], ...]:
    """Build the playable song/chart catalog from the songlist + database."""

    charts: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    songs = load_songlist().get("songs") or []

    if not isinstance(songs, list):
        return ()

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

            chart = get_song_chart(str(song_id), difficulty)

            if not chart or chart.get("chart_constant") is None:
                continue

            key = (str(song_id), difficulty)

            if key in seen:
                continue

            seen.add(key)
            charts.append(chart)

    return tuple(sorted(charts, key=chart_sort_key))


def clear_catalog_cache() -> None:
    build_chart_catalog.cache_clear()


def _target_for_bucket(profile: dict[str, Any], bucket: str) -> float:
    return float(profile["training_targets"][f"{bucket}_cc"])


def candidate_score(
    chart: dict[str, Any],
    target_cc: float,
    recent_artists: set[str],
) -> float:
    """Score a chart candidate against the player's target.

    Only two terms remain: closeness to the target chart constant, and a bonus
    for artists the player has not played recently. Recency and repetition no
    longer reduce the score.
    """

    cc = float(chart["chart_constant"])

    distance = abs(cc - target_cc)
    score = max(0.0, 4.0 - distance * DISTANCE_PENALTY)

    artist = str(chart.get("artist") or "").casefold()

    if artist and artist != "unknown" and artist not in recent_artists:
        score += ARTIST_NOVELTY_BONUS

    return score


def _score_tier(
    catalog: Sequence[dict[str, Any]],
    target: float,
    cc_range: float,
    *,
    exclude_played: bool,
    played_charts: set[tuple[str, int]],
    recent_artists: set[str],
) -> list[tuple[float, dict[str, Any]]]:
    scored: list[tuple[float, dict[str, Any]]] = []

    for chart in catalog:
        key = _chart_key(chart)

        if exclude_played and key in played_charts:
            continue

        if abs(float(chart["chart_constant"]) - target) > cc_range:
            continue

        scored.append(
            (
                candidate_score(
                    chart,
                    target,
                    recent_artists,
                ),
                chart,
            )
        )

    scored.sort(key=lambda item: (-item[0], chart_sort_key(item[1])))

    return scored


def build_candidates(
    profile: dict[str, Any],
    b50: list[dict[str, Any]],
    r30: list[dict[str, Any]],
    catalog: Sequence[dict[str, Any]] | None = None,
    *,
    rng: Random,
    candidate_count: int | None = None,
) -> dict[str, list[tuple[float, dict[str, Any]]]]:
    """Build a scored candidate pool for each training bucket.

    Each bucket maps to a list of ``(score, chart)`` pairs so the selector can
    weight choices by score. Charts already present in B50/R30 are excluded
    whenever possible. Wider chart-constant windows and already-played charts
    are only used when a bucket cannot otherwise be filled.
    """

    if catalog is None:
        catalog = build_chart_catalog()
    else:
        catalog = tuple(catalog)

    if candidate_count is None:
        candidate_count = Config.RECOMMENDATION_CANDIDATES_PER_BUCKET

    candidate_count = max(1, int(candidate_count))
    pool_size = candidate_count * 3

    recent_artists = {
        str(record.get("artist")).casefold() for record in r30 if record.get("artist")
    }

    played_charts = {
        key for key in (_chart_key(record) for record in b50 + r30) if key is not None
    }

    result: dict[str, list[tuple[float, dict[str, Any]]]] = {}

    for bucket in BUCKETS:
        target = _target_for_bucket(profile, bucket)
        best: list[tuple[float, dict[str, Any]]] = []
        chosen: list[tuple[float, dict[str, Any]]] = []

        for cc_range, exclude_played in CANDIDATE_TIERS:
            scored = _score_tier(
                catalog,
                target,
                cc_range,
                exclude_played=exclude_played,
                played_charts=played_charts,
                recent_artists=recent_artists,
            )

            if len(scored) > len(best):
                best = scored

            if len(scored) >= candidate_count:
                chosen = rng.sample(scored[:pool_size], candidate_count)
                break

        if not chosen:
            chosen = best

        result[bucket] = chosen

    return result
