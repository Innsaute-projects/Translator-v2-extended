"""The /stats command."""

import discord

from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import _guild_id, _require_guild


def register(bot: TranslateBot) -> None:
    """Add /stats to bot.tree."""
    @bot.tree.command(name="stats", description="Show translation stats for this server.")
    async def stats_command(interaction: discord.Interaction):
        if not await _require_guild(interaction):
            return
        data = bot.stats.get(_guild_id(interaction))
        embed = discord.Embed(title="Translation stats", color=discord.Color.blurple())
        embed.add_field(name="Total translated", value=str(data["total"]), inline=False)
        if data["by_language"]:
            top = sorted(data["by_language"].items(), key=lambda kv: kv[1], reverse=True)[:5]
            embed.add_field(name="Top source languages", value="\n".join(f"`{lang}` — {n}" for lang, n in top), inline=False)
        embed.add_field(name="API calls", value=f"{data['api_calls']}\n{data['api_calls_today']} today", inline=True)
        embed.add_field(name="Nothing to translate", value=str(data["not_needed"]), inline=True)
        embed.add_field(name="Cache hits", value=str(data["cache_hits"]), inline=True)
        embed.add_field(
            name="Cache size",
            value=f"{len(bot.cache)}/{bot.cache.max_entries} entries\n{bot.cache.total_chars}/{bot.cache.max_chars} chars",
            inline=True,
        )
        if data["since"]:
            embed.set_footer(text=f"Tracking since {data['since']}")
        await interaction.response.send_message(embed=embed)
