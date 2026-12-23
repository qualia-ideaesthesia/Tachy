"""Account linking and memory management commands."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands

from constants import MAX_MEMORY
from database import get_user_id, link_user, set_user_memory

from .helpers import require_linked_user, respond

logger = logging.getLogger(__name__)


class AccountCog(commands.Cog):
    """Commands that manage the Discord <-> Arcaea account link."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="link",
        description="Link your Arcaea account to Discord.",
    )
    @app_commands.describe(username="Arcaea username")
    async def link(
        self,
        interaction: discord.Interaction,
        username: str,
    ) -> None:
        username = username.strip()

        if not username:
            await respond(interaction, "Arcaea username must not be empty.")
            return

        try:
            arcaea_user_id = await asyncio.to_thread(get_user_id, username)
        except Exception:
            logger.exception(
                "Failed to look up Arcaea username=%r",
                username,
            )
            await respond(
                interaction,
                "Failed to query the Arcaea database.",
            )
            return

        if arcaea_user_id is None:
            await respond(
                interaction,
                f"Arcaea user '{discord.utils.escape_markdown(username)}' "
                "was not found.",
            )
            return

        try:
            await asyncio.to_thread(
                link_user,
                interaction.user.id,
                username,
                arcaea_user_id,
            )
        except Exception:
            logger.exception(
                "Failed to link discord_user_id=%s to arcaea_user_id=%s",
                interaction.user.id,
                arcaea_user_id,
            )
            await respond(interaction, "Failed to save the account link.")
            return

        await respond(
            interaction,
            "Successfully linked to Arcaea user "
            f"'{discord.utils.escape_markdown(username)}'.",
        )

    @app_commands.command(
        name="changemem",
        description="Change your Arcaea account's memory value.",
    )
    @app_commands.describe(memory="The new memory value")
    async def changemem(
        self,
        interaction: discord.Interaction,
        memory: int,
    ) -> None:
        arcaea_user_id = await require_linked_user(interaction)

        if arcaea_user_id is None:
            return

        if not 0 < memory <= MAX_MEMORY:
            await respond(
                interaction,
                f"Memory value must be between 1 and {MAX_MEMORY:,}.",
            )
            return

        await interaction.response.defer(ephemeral=True)

        try:
            success = await asyncio.to_thread(
                set_user_memory,
                arcaea_user_id,
                memory,
            )
        except Exception:
            logger.exception(
                "Failed to change memory for arcaea_user_id=%s",
                arcaea_user_id,
            )
            await interaction.followup.send(
                "Failed to update the memory value.",
                ephemeral=True,
            )
            return

        if not success:
            await interaction.followup.send(
                f"Arcaea user '{arcaea_user_id}' was not found.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Successfully changed memory value to `{memory}`.",
            ephemeral=True,
        )
