"""Environment-backed configuration for Tachy.

All values are read once at import time. ``Config.validate()`` should be called
before starting the bot so configuration problems surface immediately instead
of failing later inside a command.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import ClassVar

PROJECT_ROOT = Path(__file__).resolve().parent.parent

try:  # Optional convenience: load .env when python-dotenv is installed.
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency
    load_dotenv = None

if load_dotenv is not None:  # pragma: no cover - environment dependent
    load_dotenv(PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)

_INVALID_ENV: list[str] = []


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else value


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        _INVALID_ENV.append(f"{name} must be an integer (got {raw!r})")
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        _INVALID_ENV.append(f"{name} must be a number (got {raw!r})")
        return default


def _env_path(name: str, default: Path | None = None) -> Path | None:
    raw = _env(name)
    if not raw:
        return default
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


class Config:
    # Discord
    DISCORD_BOT_TOKEN = _env("TACHY_DISCORD_BOT_TOKEN")

    # Arcaea server API
    SERVER_URL = _env("TACHY_SERVER_URL").rstrip("/")
    API_TOKEN = _env("TACHY_API_TOKEN")
    API_TIMEOUT = _env_int("TACHY_API_TIMEOUT", 10)
    API_RETRIES = _env_int("TACHY_API_RETRIES", 2)

    # Local / server databases
    DB_PATH = _env_path("TACHY_DB_PATH")
    LINK_DB_PATH = _env_path(
        "TACHY_LINK_DB_PATH",
        PROJECT_ROOT / "tachy.db",
    )
    SQLITE_TIMEOUT = _env_float("TACHY_SQLITE_TIMEOUT", 10.0)

    # Static assets
    SONGLIST_PATH = _env_path("TACHY_SONGLIST_PATH")
    JACKET_PATH = _env_path("TACHY_JACKET_PATH")
    FONT_PATH = _env_path(
        "TACHY_FONT_PATH",
        PROJECT_ROOT / "files" / "Exo-Medium.ttf",
    )
    TMP_DIR = _env_path(
        "TACHY_TMP_DIR",
        Path(tempfile.gettempdir()) / "tachy",
    )

    # Song metadata
    # 0 means "detect automatically" (legacy databases store CC * 10).
    CHART_CONSTANT_SCALE = _env_float("TACHY_CHART_CONSTANT_SCALE", 0.0)

    # OpenAI-compatible LLM endpoint
    OPENAI_BASE_URL = _env("OPENAI_BASE_URL").rstrip("/")
    OPENAI_API_KEY = _env("OPENAI_API_KEY")
    OPENAI_MODEL = _env("OPENAI_MODEL")
    OPENAI_TIMEOUT = _env_int("OPENAI_TIMEOUT", 90)
    OPENAI_TEMPERATURE = _env_float("OPENAI_TEMPERATURE", 0.3)
    OPENAI_MAX_TOKENS = _env_int("OPENAI_MAX_TOKENS", 1024)
    OPENAI_MAX_ATTEMPTS = _env_int("OPENAI_MAX_ATTEMPTS", 2)
    OPENAI_REASONING_EFFORT = _env("OPENAI_REASONING_EFFORT", "none")

    # Recommendations
    RECOMMENDATION_CANDIDATES_PER_BUCKET = _env_int(
        "TACHY_RECOMMENDATION_CANDIDATES_PER_BUCKET",
        12,
    )
    # Empty means "use a fresh random generator every run".
    RECOMMENDATION_RANDOM_SEED = (
        _env("TACHY_RECOMMENDATION_SEED") or None
    )

    # Discord embed colors per difficulty class
    RATING_CLASS_COLORS: ClassVar[dict[int, tuple[int, int, int]]] = {
        0: (10, 130, 190),
        1: (100, 140, 60),
        2: (80, 25, 75),
        3: (130, 35, 40),
        4: (161, 132, 181),
    }

    # Backwards-compatible attribute names.
    RATING_CLASS_0_COLOR = RATING_CLASS_COLORS[0]
    RATING_CLASS_1_COLOR = RATING_CLASS_COLORS[1]
    RATING_CLASS_2_COLOR = RATING_CLASS_COLORS[2]
    RATING_CLASS_3_COLOR = RATING_CLASS_COLORS[3]
    RATING_CLASS_4_COLOR = RATING_CLASS_COLORS[4]

    @classmethod
    def llm_configured(cls) -> bool:
        """Return True when the recommendation LLM endpoint is usable."""

        return bool(cls.OPENAI_BASE_URL and cls.OPENAI_MODEL)

    @classmethod
    def validate(cls) -> None:
        """Validate required configuration and raise ``ConfigError``.

        Optional assets only produce warnings; missing core settings abort
        startup with every problem listed at once.
        """

        problems: list[str] = list(_INVALID_ENV)

        required_env = {
            "TACHY_DISCORD_BOT_TOKEN": cls.DISCORD_BOT_TOKEN,
            "TACHY_SERVER_URL": cls.SERVER_URL,
            "TACHY_API_TOKEN": cls.API_TOKEN,
        }

        for name, value in required_env.items():
            if not value:
                problems.append(f"{name} is not set")

        if cls.DB_PATH is None:
            problems.append("TACHY_DB_PATH is not set")
        elif not cls.DB_PATH.is_file():
            problems.append(f"TACHY_DB_PATH does not exist: {cls.DB_PATH}")

        if cls.SONGLIST_PATH is None:
            problems.append("TACHY_SONGLIST_PATH is not set")
        elif not cls.SONGLIST_PATH.is_file():
            problems.append(
                f"TACHY_SONGLIST_PATH does not exist: {cls.SONGLIST_PATH}"
            )

        if (
            cls.LINK_DB_PATH is not None
            and cls.LINK_DB_PATH.exists()
            and not cls.LINK_DB_PATH.is_file()
        ):
            problems.append(
                f"TACHY_LINK_DB_PATH is not a file: {cls.LINK_DB_PATH}"
            )

        if cls.JACKET_PATH is not None and not cls.JACKET_PATH.is_dir():
            problems.append(
                f"TACHY_JACKET_PATH is not a directory: {cls.JACKET_PATH}"
            )

        if cls.RECOMMENDATION_CANDIDATES_PER_BUCKET < 1:
            problems.append(
                "TACHY_RECOMMENDATION_CANDIDATES_PER_BUCKET must be >= 1"
            )

        if cls.OPENAI_MAX_ATTEMPTS < 1:
            problems.append("OPENAI_MAX_ATTEMPTS must be >= 1")

        if cls.API_TIMEOUT <= 0:
            problems.append("TACHY_API_TIMEOUT must be > 0")

        if cls.API_RETRIES < 0:
            problems.append("TACHY_API_RETRIES must be >= 0")

        if cls.OPENAI_TIMEOUT <= 0:
            problems.append("OPENAI_TIMEOUT must be > 0")

        if problems:
            raise ConfigError(
                "Invalid Tachy configuration:\n- " + "\n- ".join(problems)
            )

        for label, path in (
            ("TACHY_FONT_PATH", cls.FONT_PATH),
        ):
            if path is not None and not path.is_file():
                logger.warning("%s does not exist: %s", label, path)

        if cls.JACKET_PATH is None:
            logger.warning(
                "TACHY_JACKET_PATH is not set; album covers will be omitted"
            )

        if not cls.llm_configured():
            logger.warning(
                "OPENAI_BASE_URL/OPENAI_MODEL are not set; "
                "recommendations will use the deterministic fallback selector"
            )
