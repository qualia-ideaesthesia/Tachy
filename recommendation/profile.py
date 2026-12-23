"""Player profile construction and training target estimation."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from random import Random
from typing import Any

from constants import get_difficulty_name

from .scoring import SCORE_STABLE, score_band


def _median(values: list[float], default: float = 0.0) -> float:
    return statistics.median(values) if values else default


def _mean(values: list[float], default: float = 0.0) -> float:
    return statistics.fmean(values) if values else default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_record(record: dict[str, Any]) -> dict[str, Any] | None:
    """Return a record with numeric fields coerced, or None if unusable."""

    if not isinstance(record, dict):
        return None

    cc = record.get("chart_constant")

    if cc is None:
        return None

    try:
        cc = float(cc)
        score = int(record.get("score", 0))
    except (TypeError, ValueError):
        return None

    if cc <= 0 or score <= 0:
        return None

    return record | {
        "chart_constant": cc,
        "score": score,
    }


def aggregate_by_cc(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group records by chart constant and summarize each bucket."""

    buckets: dict[float, list[dict[str, Any]]] = {}

    for record in records:
        clean = safe_record(record)

        if clean is None:
            continue

        cc = round(clean["chart_constant"], 2)
        buckets.setdefault(cc, []).append(clean)

    result = []

    for cc, items in sorted(buckets.items()):
        scores = [item["score"] for item in items]

        result.append(
            {
                "chart_constant": cc,
                "plays": len(items),
                "avg_score": round(_mean(scores), 0),
                "median_score": round(_median(scores), 0),
                "best_score": max(scores),
                "min_score": min(scores),
                "avg_play_rating": round(
                    _mean([_to_float(item.get("play_rating")) for item in items]),
                    3,
                ),
                "score_bands": dict(Counter(score_band(score) for score in scores)),
            }
        )

    return result


def difficulty_counts(records: list[dict[str, Any]]) -> dict[str, int]:
    """Count records per difficulty name."""

    return dict(
        Counter(
            get_difficulty_name(_to_int(record.get("difficulty"), -1))
            for record in records
        )
    )


def recent_song_counts(records: list[dict[str, Any]]) -> Counter[str]:
    """Count how often each song appears in a record list."""

    return Counter(
        str(record.get("song_id")) for record in records if record.get("song_id")
    )


def estimate_training_cc(
    b50: list[dict[str, Any]],
    r30: list[dict[str, Any]],
    official_ptt: float,
    rng: Random,
) -> dict[str, float]:
    """Estimate warm-up, base, and challenge chart constants."""

    valid_b50 = [item for item in (safe_record(r) for r in b50) if item]
    valid_r30 = [item for item in (safe_record(r) for r in r30) if item]

    b50_cc = [item["chart_constant"] for item in valid_b50]
    r30_cc = [item["chart_constant"] for item in valid_r30]

    normal_recent = [
        item["chart_constant"] for item in valid_r30 if item["score"] >= SCORE_STABLE
    ]

    recent_center = _median(
        normal_recent,
        _median(r30_cc, _median(b50_cc, official_ptt)),
    )

    b50_sorted = sorted(b50_cc)

    if b50_sorted:
        upper_middle_index = max(
            0,
            min(
                len(b50_sorted) - 1,
                math.ceil(len(b50_sorted) * 0.65) - 1,
            ),
        )
        ceiling_center = b50_sorted[upper_middle_index]
    else:
        ceiling_center = recent_center

    base = (recent_center * 0.63) + (ceiling_center * 0.37)

    warmup = base - 0.75 + rng.uniform(-0.13, 0.06)
    challenge = base + 0.4 + rng.uniform(-0.06, 0.13)

    return {
        "warmup_cc": round(max(0.0, warmup), 2),
        "base_cc": round(max(0.0, base), 2),
        "challenge_cc": round(max(0.0, challenge), 2),
    }


def build_player_profile(
    brief: dict[str, Any],
    b50_response: dict[str, Any],
    r30_response: dict[str, Any],
    rng: Random,
) -> dict[str, Any]:
    """Build a player profile from brief, B50, and R30 data."""

    b50 = b50_response.get("data", [])
    r30 = r30_response.get("data", [])

    official_ptt = _to_float(brief.get("rating_ptt"), 0.0)

    training = estimate_training_cc(b50, r30, official_ptt, rng)

    valid_r30 = [item for item in (safe_record(r) for r in r30) if item]
    valid_b50 = [item for item in (safe_record(r) for r in b50) if item]

    recent_scores = [item["score"] for item in valid_r30]
    b50_scores = [item["score"] for item in valid_b50]

    recent_counts = recent_song_counts(r30)
    repeated_recent = [song for song, count in recent_counts.items() if count > 1]

    return {
        "user_id": brief.get("user_id"),
        "name": brief.get("name", "Unknown"),
        "official_ptt": round(official_ptt, 5),
        "b50_ptt": round(_to_float(b50_response.get("b50_ptt")), 5),
        "r10_ptt": round(_to_float(r30_response.get("r10_ptt")), 5),
        "record_counts": {
            "b50": len(b50),
            "r30": len(r30),
        },
        "valid_record_counts": {
            "b50": len(valid_b50),
            "r30": len(valid_r30),
        },
        "score_summary": {
            "b50_average": round(_mean(b50_scores), 0),
            "b50_median": round(_median(b50_scores), 0),
            "r30_average": round(_mean(recent_scores), 0),
            "r30_median": round(_median(recent_scores), 0),
        },
        "chart_constant_profile": {
            "b50": aggregate_by_cc(b50),
            "r30": aggregate_by_cc(r30),
        },
        "recent_behavior": {
            "difficulty_counts": difficulty_counts(r30),
            "repeated_song_ids": repeated_recent,
            "unique_recent_songs": len(recent_counts),
        },
        "training_targets": training,
    }
