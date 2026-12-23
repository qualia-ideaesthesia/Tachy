"""Play rating and score band helpers."""

from __future__ import annotations

SCORE_PERFECT = 10_000_000
SCORE_EXCELLENT = 9_900_000
SCORE_STABLE = 9_700_000
SCORE_STRETCH = 9_500_000


def calculate_play_rating(chart_constant: float, score: int) -> float:
    """Calculate an Arcaea play rating from chart constant and score."""

    if score >= SCORE_PERFECT:
        return chart_constant + 2.0

    if score < 9_800_000:
        return max(chart_constant + (score - 9_500_000) / 300_000, 0.0)

    return chart_constant + 1.0 + (score - 9_800_000) / 200_000


def score_band(score: int) -> str:
    """Classify a score into a coarse performance band."""

    if score >= SCORE_PERFECT:
        return "perfect"

    if score >= SCORE_EXCELLENT:
        return "excellent"

    if score >= SCORE_STABLE:
        return "stable"

    if score >= SCORE_STRETCH:
        return "stretch"

    return "struggle"
