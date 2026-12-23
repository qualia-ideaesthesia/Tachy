"""Best 50 image command."""

from __future__ import annotations

import asyncio
import datetime
import logging
import os
import uuid
from pathlib import Path
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from api import RECORD_COUNT, fetch_user_best, fetch_user_brief
from database import get_visual_profile
from render import create_image, get_album_cover

from .helpers import require_linked_user

logger = logging.getLogger(__name__)


async def _fetch_profile(user_id: int) -> dict[str, Any] | None:
    try:
        return await asyncio.to_thread(fetch_user_brief, user_id)
    except Exception:
        logger.warning(
            "Failed to fetch profile for arcaea_user_id=%s",
            user_id,
            exc_info=True,
        )
        return None


class B50Cog(commands.Cog):
    """Generate the B50 image."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name=f"b{RECORD_COUNT}",
        description=f"Fetch your best {RECORD_COUNT} records.",
    )
    async def b50(self, interaction: discord.Interaction) -> None:
        arcaea_user_id = await require_linked_user(interaction)

        if arcaea_user_id is None:
            return

        await interaction.response.defer()

        try:
            records, profile = await asyncio.gather(
                asyncio.to_thread(fetch_user_best, arcaea_user_id),
                _fetch_profile(arcaea_user_id),
            )
        except Exception:
            logger.exception(
                "B%s API request failed for arcaea_user_id=%s",
                RECORD_COUNT,
                arcaea_user_id,
            )
            await interaction.followup.send("Failed to fetch data from the server.")
            return

        if not records:
            await interaction.followup.send("No records were found.")
            return

        filename_base = f"b{RECORD_COUNT}_{uuid.uuid4().hex}"
        image_path: str | None = None

        for record in records:
            record["cover_path"] = get_album_cover(record["song_id"])

        try:
            visual = await asyncio.to_thread(get_visual_profile, arcaea_user_id)
        except Exception:
            logger.warning(
                "Failed to read visual profile for arcaea_user_id=%s",
                arcaea_user_id,
                exc_info=True,
            )
            visual = None

        try:
            image_path = await asyncio.to_thread(
                create_image,
                records,
                filename_base,
                player_name=profile["name"] if profile else None,
                ptt=profile["rating_ptt"] if profile else None,
                generated_on=datetime.date.today().strftime("%Y/%m/%d"),
                user=visual,
            )

            if profile:
                username = discord.utils.escape_markdown(profile["name"])
                description = (
                    f"Username: **{username}** · " f"PTT: `{profile['rating_ptt']:.3f}`"
                )
            else:
                description = f"User ID: `{arcaea_user_id}`"

            filename = os.path.basename(image_path)

            embed = discord.Embed(
                title=f"Tachy's B{RECORD_COUNT} Generation",
                description=description,
                color=0x808080,
            )
            embed.set_image(url=f"attachment://{filename}")

            await interaction.followup.send(
                embed=embed,
                file=discord.File(image_path, filename=filename),
            )
        except Exception:
            logger.exception(
                "B%s image creation/sending failed for arcaea_user_id=%s",
                RECORD_COUNT,
                arcaea_user_id,
            )
            await interaction.followup.send(
                f"Failed to generate the B{RECORD_COUNT} image."
            )
        finally:
            if image_path:
                Path(image_path).unlink(missing_ok=True)
