"""LLM-based selection of recommended charts."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from random import Random
from typing import Any

import requests

from config import Config
from constants import DIFFICULTY_IDS

from .errors import RecommendationError

logger = logging.getLogger(__name__)

BUCKETS = ("warmup", "base", "challenge")

SYSTEM_PROMPT = """
You are Tachy.

Your only task is to select one chart from each candidate bucket.

Select exactly:
- one warmup chart
- one base chart
- one challenge chart

Use only the supplied candidates.
Never invent song IDs or difficulties.
difficulty_class is the integer chart difficulty:
0=PST, 1=PRS, 2=FTR, 3=BYD, 4=ETR.

Pick each chart from the candidates listed under its bucket.
Do not select the same chart (song_id + difficulty_class) for two buckets.

Do not explain your choices.
Do not provide reasons.
Do not analyze.
Do not output commentary.
Do not output Markdown.
Do not output code fences.

Return ONLY this JSON object:

{"recommendations":[{"bucket":"warmup","song_id":"VALID_ID","difficulty_class":2},{"bucket":"base","song_id":"VALID_ID","difficulty_class":2},{"bucket":"challenge","song_id":"VALID_ID","difficulty_class":2}]}
""".strip()


def compact_profile_for_llm(profile: dict[str, Any]) -> dict[str, Any]:
    """Reduce the player profile to the fields the LLM needs."""

    return {
        "name": profile["name"],
        "official_ptt": profile["official_ptt"],
        "b50_ptt": profile["b50_ptt"],
        "r10_ptt": profile["r10_ptt"],
        "score_summary": profile["score_summary"],
        "recent_behavior": profile["recent_behavior"],
        "training_targets": profile["training_targets"],
        "b50_cc_profile": profile["chart_constant_profile"]["b50"],
        "r30_cc_profile": profile["chart_constant_profile"]["r30"],
    }


def compact_candidates(
    candidates: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    """Reduce candidate charts to the fields the LLM needs."""

    return {
        bucket: [
            {
                "song_id": str(chart["song_id"]),
                "song_name": chart["song_name"],
                "artist": chart["artist"],
                "difficulty_class": int(chart["difficulty"]),
                "difficulty": chart["difficulty_name"],
                "chart_constant": float(chart["chart_constant"]),
                "display_level": chart["display_level"],
                "chart_designer": chart.get("chart_designer", ""),
            }
            for chart in items
        ]
        for bucket, items in candidates.items()
    }


def parse_json_object(text: str) -> dict[str, Any]:
    """Extract a JSON object from a possibly decorated LLM response."""

    text = (text or "").strip()

    if text.startswith("```"):
        lines = text.splitlines()

        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    try:
        value = json.loads(text)

        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    fenced = re.search(
        r"```(?:json)?\s*(\{.*?\})\s*```",
        text,
        re.DOTALL | re.IGNORECASE,
    )

    if fenced:
        try:
            value = json.loads(fenced.group(1))

            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    decoder = json.JSONDecoder()

    while start >= 0:
        try:
            value, _ = decoder.raw_decode(text[start:])

            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass

        start = text.find("{", start + 1)

    raise RecommendationError("LLM returned invalid JSON")


def _resolve_difficulty(
    item: dict[str, Any],
    bucket_charts: Sequence[dict[str, Any]],
    song_id: str,
) -> int | None:
    raw = item.get("difficulty_class", item.get("difficulty"))

    if isinstance(raw, bool):
        raw = None

    if isinstance(raw, int):
        return raw

    if isinstance(raw, str):
        text = raw.strip()

        if text.lstrip("+-").isdigit():
            return int(text)

        if text.upper() in DIFFICULTY_IDS:
            return DIFFICULTY_IDS[text.upper()]

    # Tolerate a missing difficulty only when it is unambiguous.
    matching = [
        int(chart["difficulty"])
        for chart in bucket_charts
        if str(chart["song_id"]) == song_id
    ]

    if len(matching) == 1:
        return matching[0]

    return None


def validate_llm_result(
    result: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Validate the LLM selection against the candidate pools."""

    recommendations = result.get("recommendations")

    if not isinstance(recommendations, list):
        raise RecommendationError("LLM response has no recommendations list")

    charts_by_bucket = {bucket: list(items) for bucket, items in candidates.items()}

    normalized: dict[str, dict[str, Any]] = {}
    used: set[tuple[str, int]] = set()

    for item in recommendations:
        if not isinstance(item, dict):
            continue

        bucket = str(item.get("bucket", "")).strip().lower()
        song_id = str(item.get("song_id", "")).strip()

        if bucket not in BUCKETS or not song_id:
            continue

        bucket_charts = charts_by_bucket.get(bucket, [])
        difficulty = _resolve_difficulty(item, bucket_charts, song_id)

        if difficulty is None:
            continue

        chart = next(
            (
                chart
                for chart in bucket_charts
                if str(chart["song_id"]) == song_id
                and int(chart["difficulty"]) == difficulty
            ),
            None,
        )

        if chart is None:
            continue

        if bucket in normalized:
            continue

        key = (song_id, difficulty)

        if key in used:
            raise RecommendationError(
                "LLM selected the same chart for multiple buckets"
            )

        normalized[bucket] = {
            "bucket": bucket,
            "song_id": song_id,
            "difficulty": difficulty,
        }
        used.add(key)

    missing = [bucket for bucket in BUCKETS if bucket not in normalized]

    if missing:
        raise RecommendationError("LLM omitted required buckets: " + ", ".join(missing))

    return [normalized[bucket] for bucket in BUCKETS]


def select_deterministic(
    candidates: dict[str, list[tuple[float, dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Pick the highest-ranked unique chart for each bucket.

    Candidates are ``(score, chart)`` pairs sorted by descending score, so the
    first unused entry in each bucket is the best available chart. Buckets are
    resolved in order and each later bucket is restricted to charts at or above
    the previously chosen chart constant, keeping the result monotonic.
    """

    selected: list[dict[str, Any]] = []
    used: set[tuple[str, int]] = set()
    min_cc: float | None = None

    for bucket in BUCKETS:
        pool = _bucket_pool(candidates, bucket, used, min_cc)

        if not pool:
            raise RecommendationError(
                f"No unique candidate available for bucket: {bucket}"
            )

        _score, chart = pool[0]
        key = (str(chart["song_id"]), int(chart["difficulty"]))
        used.add(key)
        min_cc = float(chart["chart_constant"])

        selected.append(
            {
                "bucket": bucket,
                "song_id": key[0],
                "difficulty": key[1],
            }
        )

    return selected


def _bucket_pool(
    candidates: dict[str, list[tuple[float, dict[str, Any]]]],
    bucket: str,
    used: set[tuple[str, int]],
    min_cc: float | None,
) -> list[tuple[float, dict[str, Any]]]:
    """Unused candidates for a bucket, optionally bounded below by ``min_cc``."""

    pool = [
        (score, chart)
        for score, chart in candidates.get(bucket, [])
        if (str(chart["song_id"]), int(chart["difficulty"])) not in used
        and (min_cc is None or float(chart["chart_constant"]) >= min_cc)
    ]

    if not pool and min_cc is not None:
        # No candidate clears the monotonic floor; relax it rather than fail.
        pool = [
            (score, chart)
            for score, chart in candidates.get(bucket, [])
            if (str(chart["song_id"]), int(chart["difficulty"])) not in used
        ]

    return pool


def select_weighted(
    candidates: dict[str, list[tuple[float, dict[str, Any]]]],
    rng: Random,
) -> list[dict[str, Any]]:
    """Pick one chart per bucket, weighted by candidate score.

    Candidates are ``(score, chart)`` pairs. Higher scores are more likely to
    be chosen; a chart already selected for another bucket is skipped. Buckets
    are resolved in order and each later bucket is restricted to charts at or
    above the previously chosen chart constant, so the result is monotonic
    (warm-up <= base <= challenge). When all weights in a bucket are zero, the
    highest-scoring chart is taken.
    """

    selected: list[dict[str, Any]] = []
    used: set[tuple[str, int]] = set()
    min_cc: float | None = None

    for bucket in BUCKETS:
        pool = _bucket_pool(candidates, bucket, used, min_cc)

        if not pool:
            raise RecommendationError(
                f"No unique candidate available for bucket: {bucket}"
            )

        weights = [max(0.0, float(score)) for score, _ in pool]

        if sum(weights) <= 0:
            pick = max(pool, key=lambda item: item[0])[1]
        else:
            pick = rng.choices([chart for _, chart in pool], weights=weights, k=1)[0]

        key = (str(pick["song_id"]), int(pick["difficulty"]))
        used.add(key)
        min_cc = float(pick["chart_constant"])

        selected.append(
            {
                "bucket": bucket,
                "song_id": key[0],
                "difficulty": key[1],
            }
        )

    return selected


def _truncate(text: str, limit: int = 300) -> str:
    text = (text or "").strip()

    return text if len(text) <= limit else text[:limit] + "..."


def _post_completion(
    messages: list[dict[str, str]],
    *,
    optional_parameters: bool = True,
) -> str:
    base_url = Config.OPENAI_BASE_URL

    if not base_url:
        raise RecommendationError("LLM endpoint is not configured")

    body: dict[str, Any] = {
        "model": Config.OPENAI_MODEL,
        "messages": messages,
        "temperature": Config.OPENAI_TEMPERATURE,
        "max_tokens": Config.OPENAI_MAX_TOKENS,
    }

    if optional_parameters:
        if Config.OPENAI_REASONING_EFFORT:
            body["reasoning_effort"] = Config.OPENAI_REASONING_EFFORT

        body["response_format"] = {"type": "text"}

    headers = {"Content-Type": "application/json"}

    if Config.OPENAI_API_KEY:
        headers["Authorization"] = f"Bearer {Config.OPENAI_API_KEY}"

    response = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers=headers,
        json=body,
        timeout=Config.OPENAI_TIMEOUT,
    )

    if response.status_code in (400, 422) and optional_parameters:
        logger.warning(
            "LLM rejected optional parameters; retrying without them: %s",
            _truncate(response.text),
        )
        return _post_completion(messages, optional_parameters=False)

    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise RecommendationError("LLM returned an invalid JSON payload") from exc

    if not isinstance(payload, dict):
        raise RecommendationError("LLM returned an unexpected payload")

    choices = payload.get("choices") or []

    if not isinstance(choices, list) or not choices:
        raise RecommendationError("LLM returned no choices")

    message = choices[0].get("message") or {}

    if not isinstance(message, dict):
        raise RecommendationError("LLM returned an invalid message")

    content = message.get("content") or ""

    if not isinstance(content, str) or not content.strip():
        raise RecommendationError("LLM returned empty content")

    return content


def ask_llm(
    profile: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Ask the LLM to select one chart per bucket."""

    if not Config.llm_configured():
        raise RecommendationError("LLM endpoint is not configured")

    if not any(candidates.get(bucket) for bucket in BUCKETS):
        raise RecommendationError("No eligible song candidates were found")

    user_payload = {
        "player": compact_profile_for_llm(profile),
        "candidates": compact_candidates(candidates),
    }

    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": json.dumps(
                user_payload,
                ensure_ascii=False,
            ),
        },
    ]

    last_error: RecommendationError | None = None

    for attempt in range(Config.OPENAI_MAX_ATTEMPTS):
        if attempt:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Invalid output. "
                        "Return only the required JSON object with exactly "
                        "three different chart selections, including "
                        "difficulty_class. Do not explain anything."
                    ),
                }
            )

        content = _post_completion(messages)

        try:
            return validate_llm_result(
                parse_json_object(content),
                candidates,
            )
        except RecommendationError as exc:
            last_error = exc
            logger.debug("LLM selection attempt %s failed: %s", attempt + 1, exc)

    raise last_error or RecommendationError("LLM returned an invalid recommendation")
