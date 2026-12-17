"""Glossary commands and /stats."""

import discord
from discord import app_commands

from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import _guild_id, _require_guild, _require_guild_admin, _save_note


def register(bot: TranslateBot) -> None:
    """Add the /glossary group (add, remove, list) and /stats to bot.tree."""
    glossary_group = app_commands.Group(name="glossary", description="Terms the translator should never translate.")

    @glossary_group.command(name="add", description="Mod only. Add a term the translator should never translate.")
    @app_commands.describe(term="The word/name to leave untouched")
    async def glossary_add(interaction: discord.Interaction, term: str):
        if not await _require_guild_admin(interaction):
            return
        term = term.strip()
        if not term:
            text = "❌ Empty term."
        elif bot.glossary.add(_guild_id(interaction), term):
            bot.bump_revision(_guild_id(interaction))
            text = f"✅ Added `{term}` to the glossary." + _save_note(bot.glossary)
        else:
            text = f"`{term}` is already in the glossary."
        await interaction.response.send_message(text, ephemeral=True)

    @glossary_group.command(name="remove", description="Mod only. Remove a term from the glossary.")
    @app_commands.describe(term="The word/name to remove")
    async def glossary_remove(interaction: discord.Interaction, term: str):
        if not await _require_guild_admin(interaction):
            return
        term = term.strip()
        if bot.glossary.remove(_guild_id(interaction), term):
            bot.bump_revision(_guild_id(interaction))
            text = f"✅ Removed `{term}` from the glossary." + _save_note(bot.glossary)
        else:
            text = f"`{term}` wasn't in the glossary."
        await interaction.response.send_message(text, ephemeral=True)

    @glossary_group.command(name="list", description="Show the current glossary.")
    async def glossary_list(interaction: discord.Interaction):
        if not await _require_guild(interaction):
            return
        terms = bot.glossary.terms(_guild_id(interaction))
        text = ("**Glossary:**\n" + "\n".join(f"• {t}" for t in terms)) if terms else "The glossary is empty."
        await interaction.response.send_message(text, ephemeral=True)

    bot.tree.add_command(glossary_group)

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
        embed.add_field(name="API calls", value=str(data["api_calls"]), inline=True)
        embed.add_field(name="Cache hits", value=str(data["cache_hits"]), inline=True)
        embed.add_field(
            name="Cache size",
            value=f"{len(bot.cache)}/{bot.cache.max_entries} entries\n{bot.cache.total_chars}/{bot.cache.max_chars} chars",
            inline=True,
        )
        if data["since"]:
            embed.set_footer(text=f"Tracking since {data['since']}")
        await interaction.response.send_message(embed=embed)
