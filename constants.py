"""Domain constants shared across Tachy modules."""

from __future__ import annotations

RECORD_COUNT = 50
RECENT_COUNT = 30

DIFFICULTY_NAMES: dict[int, str] = {
    0: "PST",
    1: "PRS",
    2: "FTR",
    3: "BYD",
    4: "ETR",
}

DIFFICULTY_IDS: dict[str, int] = {
    name: value for value, name in DIFFICULTY_NAMES.items()
}

# SQLite INTEGER upper bound. Private servers can use memory values far above
# the 32-bit range (the reference database contains values near 10 billion).
MAX_MEMORY = 2**63 - 1


def get_difficulty_name(difficulty: int) -> str:
    """Return the display name for a difficulty class."""

    return DIFFICULTY_NAMES.get(difficulty, f"UNKNOWN({difficulty})")
