"""Tachy entry point."""

from __future__ import annotations

import logging
import sys

from bot import create_bot
from config import Config, ConfigError
from database import init_link_table

logger = logging.getLogger("tachy")


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        Config.validate()
    except ConfigError as exc:
        logger.error("%s", exc)
        return 1

    try:
        init_link_table()
    except Exception:
        logger.exception("Failed to initialize the link database")
        return 1

    bot = create_bot()

    try:
        bot.run(Config.DISCORD_BOT_TOKEN)
    except KeyboardInterrupt:
        logger.info("Shutting down")
    except Exception:
        logger.exception("Bot terminated unexpectedly")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
