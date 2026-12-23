"""Recommendation orchestration."""

from __future__ import annotations

import logging
import random
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from api import fetch_user_b50, fetch_user_brief, fetch_user_r30
from config import Config

from .candidates import BUCKETS, build_candidates, build_chart_catalog
from .errors import RecommendationError
from .llm import select_deterministic, select_weighted
from .profile import build_player_profile

logger = logging.getLogger(__name__)


def _make_rng() -> random.Random:
    seed = Config.RECOMMENDATION_RANDOM_SEED

    if seed is None:
        return random.Random()

    try:
        return random.Random(int(seed))
    except (TypeError, ValueError):
        return random.Random(seed)


def _fetch_inputs(
    user_id: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Fetch brief, B50, and R30 concurrently."""

    with ThreadPoolExecutor(
        max_workers=3,
        thread_name_prefix="tachy-fetch",
    ) as pool:
        brief = pool.submit(fetch_user_brief, user_id)
        b50 = pool.submit(fetch_user_b50, user_id)
        r30 = pool.submit(fetch_user_r30, user_id)

        return brief.result(), b50.result(), r30.result()


def _select(
    candidates: dict[str, list[tuple[float, dict[str, Any]]]],
    rng: random.Random,
) -> tuple[list[dict[str, Any]], str]:
    """Select one chart per bucket with a score-weighted random selector.

    Falls back to the deterministic highest-score selector if the weighted
    pick cannot produce a unique chart for every bucket.
    """

    try:
        return select_weighted(candidates, rng), "weighted"
    except RecommendationError:
        return select_deterministic(candidates), "deterministic"


def recommend_for_user(
    user_id: int,
    *,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Build a profile, select candidates, and return recommendations."""

    generator = rng or _make_rng()

    brief, b50_response, r30_response = _fetch_inputs(user_id)

    profile = build_player_profile(
        brief,
        b50_response,
        r30_response,
        generator,
    )

    catalog = build_chart_catalog()

    candidates = build_candidates(
        profile,
        b50_response["data"],
        r30_response["data"],
        catalog,
        rng=generator,
    )

    empty = [bucket for bucket in BUCKETS if not candidates.get(bucket)]

    if empty:
        raise RecommendationError("No candidates available for: " + ", ".join(empty))

    selections, source = _select(candidates, generator)

    chart_map = {
        (bucket, str(chart["song_id"]), int(chart["difficulty"])): chart
        for bucket, items in candidates.items()
        for _score, chart in items
    }

    recommendations = []

    for selection in selections:
        key = (
            selection["bucket"],
            selection["song_id"],
            int(selection["difficulty"]),
        )

        chart = chart_map.get(key)

        if chart is None:
            raise RecommendationError(
                "Selected chart is not part of the candidate pool"
            )

        recommendations.append({**chart, "bucket": selection["bucket"]})

    return {
        "profile": profile,
        "recommendations": recommendations,
        "selection_source": source,
    }
