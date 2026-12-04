"""Embed builders for translation replies, and the follow-up helper."""

from typing import Any, Optional

import discord

from translatebot.config import logger
from translatebot.text import _truncate
from translatebot.cache import TranslationResult


def translation_embed(
    result: TranslationResult, original: str, target_language: str,
    message: Optional[discord.Message] = None, badge: str = "", footer: str = "",
) -> discord.Embed:
    """The translation reply. With `message`, the author line shows `badge` and its author, and a Source link is
    added; without it (typed text) the author line reads "Translate".
    Description and fields are cut to Discord's limits."""
    embed = discord.Embed(
        description=_truncate(result.translation, 4096),
        color=discord.Color.blurple(),
        timestamp=message.created_at if message else None,
    )
    languages = f"({result.source_language} → {target_language})"
    if message:
        embed.set_author(name=f"{badge}{message.author.display_name}  {languages}", icon_url=message.author.display_avatar.url)
    else:
        embed.set_author(name=f"Translate  {languages}")
    embed.add_field(name="Original", value=_truncate(original, 1024), inline=False)
    if result.note:
        embed.add_field(name="Note", value=_truncate(result.note, 1024), inline=False)
    if result.answer:
        embed.add_field(name="Answer", value=_truncate(result.answer, 1024), inline=False)
    if message:
        embed.add_field(name="Source", value=f"[Jump to message]({message.jump_url})", inline=False)
    if footer:
        embed.set_footer(text=footer)
    return embed


async def _followup(interaction: discord.Interaction, **kwargs: Any) -> bool:
    """Send a private follow-up to an answered or deferred interaction. False (logged) if Discord refused it."""
    try:
        await interaction.followup.send(ephemeral=True, **kwargs)
        return True
    except discord.HTTPException as exc:
        logger.error("Failed to send ephemeral followup: %s", exc)
        return False
