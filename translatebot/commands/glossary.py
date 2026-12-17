"""Glossary commands and /stats."""

import discord
from discord import app_commands

from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import (
    _guild_id, _require_activated, _require_guild, _require_guild_admin, _save_note,
)
from translatebot.config import GLOSSARY_MAX_TERM_CHARS, GLOSSARY_MAX_TERMS

_LIST_HEADER = "**Glossary:**"
_PAGE_LIMIT = 2000  # Discord's message length limit
_PAGE_FOOTER_RESERVE = 80  # room kept free for "-# Page {p} of {n}. Use `page:` to see more."


def _glossary_pages(terms: list) -> list:
    """The glossary list split into messages that each fit Discord's limit (one bulleted term per line)."""
    room = _PAGE_LIMIT - _PAGE_FOOTER_RESERVE - len(_LIST_HEADER) - 1
    pages, lines, used = [], [], 0
    for term in terms:
        line = f"• {term}"
        if len(line) > room:  # only a term saved before the length cap can be this long
            line = line[: room - 1] + "…"
        if lines and used + len(line) + 1 > room:
            pages.append(lines)
            lines, used = [], 0
        lines.append(line)
        used += len(line) + 1
    pages.append(lines)
    return [_LIST_HEADER + "\n" + "\n".join(page) for page in pages]


def register(bot: TranslateBot) -> None:
    """Add the /glossary group (add, remove, list) and /stats to bot.tree."""
    glossary_group = app_commands.Group(name="glossary", description="Terms the translator should never translate.")

    @glossary_group.command(name="add", description="Mod only. Add a term the translator should never translate.")
    @app_commands.describe(term="The word/name to leave untouched")
    async def glossary_add(interaction: discord.Interaction, term: str):
        if not await _require_guild_admin(interaction) or not await _require_activated(interaction, bot):
            return
        term = term.strip()
        refusal = None if not term else bot.glossary.refusal(_guild_id(interaction), term)
        if not term:
            text = "❌ Empty term."
        elif refusal == "duplicate":
            text = f"`{term}` is already in the glossary."
        elif refusal == "too_long":
            text = f"❌ Keep a term to {GLOSSARY_MAX_TERM_CHARS} characters or fewer."
        elif refusal == "full":
            text = f"❌ The glossary is full ({GLOSSARY_MAX_TERMS} terms). Remove one first."
        else:
            bot.glossary.add(_guild_id(interaction), term)
            bot.bump_revision(_guild_id(interaction))
            text = f"✅ Added `{term}` to the glossary." + _save_note(bot.glossary)
        await interaction.response.send_message(text, ephemeral=True)

    @glossary_group.command(name="remove", description="Mod only. Remove a term from the glossary.")
    @app_commands.describe(term="The word/name to remove")
    async def glossary_remove(interaction: discord.Interaction, term: str):
        if not await _require_guild_admin(interaction) or not await _require_activated(interaction, bot):
            return
        term = term.strip()
        if bot.glossary.remove(_guild_id(interaction), term):
            bot.bump_revision(_guild_id(interaction))
            text = f"✅ Removed `{term}` from the glossary." + _save_note(bot.glossary)
        else:
            text = f"`{term}` wasn't in the glossary."
        await interaction.response.send_message(text, ephemeral=True)

    @glossary_group.command(name="list", description="Show the current glossary.")
    @app_commands.describe(page="Page number (default 1)")
    async def glossary_list(interaction: discord.Interaction, page: int = 1):
        if not await _require_guild(interaction):
            return
        terms = bot.glossary.terms(_guild_id(interaction))
        if not terms:
            text = "The glossary is empty."
        else:
            pages = _glossary_pages(terms)
            page = min(max(page, 1), len(pages))
            text = pages[page - 1]
            if len(pages) > 1:
                text += f"\n-# Page {page} of {len(pages)}. Use `page:` to see more."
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
