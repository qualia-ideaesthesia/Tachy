"""Discord bot factory and lifecycle."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from api import (
    build_chart_constant_index,
    build_chart_level_index,
)
from cogs import (
    AccountCog,
    B50Cog,
    GeneralCog,
    RecommendationsCog,
)
from recommendation.candidates import build_chart_catalog
from render import build_jacket_index

logger = logging.getLogger(__name__)


class TachyBot(commands.Bot):
    """Tachy's Discord client."""

    def __init__(self) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents.default(),
        )
        self.tree.on_error = self.on_app_command_error

    async def setup_hook(self) -> None:
        await self.add_cog(AccountCog(self))
        await self.add_cog(B50Cog(self))
        await self.add_cog(RecommendationsCog(self))
        await self.add_cog(GeneralCog(self))

        try:
            await asyncio.gather(
                asyncio.to_thread(build_chart_level_index),
                asyncio.to_thread(build_chart_constant_index),
                asyncio.to_thread(build_chart_catalog),
                asyncio.to_thread(build_jacket_index),
            )
        except Exception:
            logger.exception("Failed to initialize song metadata")
            raise

        await self.tree.sync()
        logger.info("Application commands synced")

    async def on_ready(self) -> None:
        logger.info(
            "%s is ready (guilds=%s)",
            self.user,
            len(self.guilds),
        )

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
    ) -> None:
        logger.error(
            "Unhandled app command error for %s",
            interaction.command.name if interaction.command else "unknown",
            exc_info=error,
        )

        message = "An unexpected error occurred. Please try again later."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(
                    message,
                    ephemeral=True,
                )
        except discord.HTTPException:
            logger.warning(
                "Failed to report an error to the user",
                exc_info=True,
            )


def create_bot() -> TachyBot:
    return TachyBot()
