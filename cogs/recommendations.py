"""Personalized recommendation command."""

from __future__ import annotations

import asyncio
import logging
import os
import uuid

import discord
import requests
from discord import app_commands
from discord.ext import commands

from recommendation import RecommendationError, recommend_for_user
from render import get_album_cover

from .helpers import require_linked_user

logger = logging.getLogger(__name__)

BUCKET_LABELS = {
    "warmup": "Warm-up",
    "base": "Base",
    "challenge": "Challenge",
}

BUCKET_COLORS = {
    "warmup": 0x4D96FF,
    "base": 0x57CC99,
    "challenge": 0xFF6B6B,
}


class RecommendationsCog(commands.Cog):
    """Generate personalized chart recommendations."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="recommendations",
        description="Get three personalized Arcaea charts for training.",
    )
    async def recommendations(
        self,
        interaction: discord.Interaction,
    ) -> None:
        arcaea_user_id = await require_linked_user(interaction)

        if arcaea_user_id is None:
            return

        await interaction.response.defer()

        try:
            result = await asyncio.to_thread(
                recommend_for_user,
                arcaea_user_id,
            )
        except RecommendationError as exc:
            logger.warning(
                "Recommendation failed for arcaea_user_id=%s: %s",
                arcaea_user_id,
                exc,
            )
            await interaction.followup.send(f"Could not create a recommendation: {exc}")
            return
        except requests.RequestException:
            logger.exception(
                "API request failed during recommendation for " "arcaea_user_id=%s",
                arcaea_user_id,
            )
            await interaction.followup.send(
                "Failed to communicate with the Arcaea server."
            )
            return
        except Exception:
            logger.exception(
                "Recommendation failed for arcaea_user_id=%s",
                arcaea_user_id,
            )
            await interaction.followup.send(
                "An unexpected error occurred while creating the recommendation."
            )
            return

        profile = result["profile"]
        recommendations = result["recommendations"]

        targets = profile["training_targets"]

        description = (
            f"Username: **{discord.utils.escape_markdown(profile['name'])}** · "
            f"PTT: `{profile['official_ptt']:.3f}`\n"
            "Recommended CCs: "
            f"Warm-up `{targets['warmup_cc']:.2f}` / "
            f"Base `{targets['base_cc']:.2f}` / "
            f"Challenge `{targets['challenge_cc']:.2f}`"
        )

        embeds = [
            discord.Embed(
                title="Tachy's Recommendations",
                description=description,
                color=0x808080,
            )
        ]
        files: list[discord.File] = []

        for recommendation in recommendations:
            bucket = recommendation["bucket"]

            embed = discord.Embed(
                title=BUCKET_LABELS.get(bucket, bucket.title()),
                color=BUCKET_COLORS.get(bucket, 0x808080),
            )

            song_name = discord.utils.escape_markdown(str(recommendation["song_name"]))
            artist = discord.utils.escape_markdown(str(recommendation["artist"]))

            embed.add_field(
                name=f"**{song_name}** — {artist}",
                value=(
                    f"{recommendation['difficulty_name']} "
                    f"{recommendation['display_level']} "
                    f"({float(recommendation['chart_constant']):.1f})"
                ),
                inline=False,
            )

            cover_path = get_album_cover(recommendation["song_id"])

            if cover_path and os.path.exists(cover_path):
                filename = f"recommendation_{bucket}_{uuid.uuid4().hex}.jpg"
                files.append(discord.File(cover_path, filename=filename))
                embed.set_thumbnail(url=f"attachment://{filename}")

            embeds.append(embed)

        await interaction.followup.send(
            embeds=embeds,
            files=files or None,
        )
