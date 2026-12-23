"""Shared helpers for slash commands."""

from __future__ import annotations

import asyncio
import logging

import discord

from database import get_linked_user_id

logger = logging.getLogger(__name__)

LINK_REQUIRED_MESSAGE = (
    'Please link your Arcaea account first using "/link <username>".'
)


async def respond(
    interaction: discord.Interaction,
    content: str,
    *,
    ephemeral: bool = True,
) -> None:
    """Reply to an interaction whether or not it has been deferred."""

    if interaction.response.is_done():
        await interaction.followup.send(content, ephemeral=ephemeral)
    else:
        await interaction.response.send_message(content, ephemeral=ephemeral)


async def require_linked_user(
    interaction: discord.Interaction,
) -> int | None:
    """Return the caller's Arcaea user ID, or reply and return None."""

    try:
        arcaea_user_id = await asyncio.to_thread(
            get_linked_user_id,
            interaction.user.id,
        )
    except Exception:
        logger.exception(
            "Failed to read link for discord_user_id=%s",
            interaction.user.id,
        )
        await respond(
            interaction,
            "Failed to read your linked Arcaea account.",
        )
        return None

    if arcaea_user_id is None:
        await respond(interaction, LINK_REQUIRED_MESSAGE)
        return None

    return arcaea_user_id
