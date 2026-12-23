"""General utility commands."""

from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands


class GeneralCog(commands.Cog):
    """Small utility commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="ping",
        description="Check the bot's response time.",
    )
    async def ping(self, interaction: discord.Interaction) -> None:
        start_time = asyncio.get_running_loop().time()

        await interaction.response.send_message("Pong!")

        response_time = round((asyncio.get_running_loop().time() - start_time) * 1000)
        latency = round(self.bot.latency * 1000)

        await interaction.edit_original_response(
            content=(f"Pong! `({latency}ms gateway, " f"{response_time}ms response)`")
        )
