"""Command helpers: permission checks, guard replies and linked-message lookup."""

from typing import Any, Optional

import discord

from translatebot.bot.core import TranslateBot
from translatebot.bot.embeds import _followup
from translatebot.config import OWNER_USER_ID, GuildSettings
from translatebot.text import _parse_message_link


def is_owner(interaction: discord.Interaction) -> bool:
    """True for the bot owner (OWNER_USER_ID), in any server or DM."""
    return interaction.user.id == OWNER_USER_ID


def is_admin(interaction: discord.Interaction) -> bool:
    """True for the server's owner or a member with Administrator; always False in a DM."""
    user, guild = interaction.user, interaction.guild
    if guild is None or not isinstance(user, discord.Member):
        return False
    return user.id == guild.owner_id or user.guild_permissions.administrator


async def _require(interaction: discord.Interaction, allowed: bool, denial: str) -> bool:
    """Return `allowed`; when False, first answer the user with `denial` (ephemeral). Every _require_* builds on it."""
    if not allowed:
        await interaction.response.send_message(denial, ephemeral=True)
    return allowed


async def _require_guild(interaction: discord.Interaction) -> bool:
    """Require a server (not a DM); answers with a refusal when it is not."""
    return await _require(interaction, interaction.guild is not None, "This command can only be used in a server.")


async def _require_activated(interaction: discord.Interaction, bot: TranslateBot) -> bool:
    """Require a server the bot is activated in (`/password`); answers with a refusal when it is not."""
    return await _require_guild(interaction) and await _require(
        interaction, bot.auth.is_authorized(interaction.guild_id), "This server must be activated with `/password` first."
    )


async def _require_admin(interaction: discord.Interaction, action: str = "do this") -> bool:
    """Require the server's owner or an administrator; `action` completes the refusal ("Only ... can <action>")."""
    return await _require(interaction, is_admin(interaction), f"Only the server owner or an administrator can {action}.")


async def _require_guild_admin(interaction: discord.Interaction, action: str = "do this") -> bool:
    """Mod-only server commands: in a server, and by its owner or an administrator (one denial at most)."""
    return await _require_guild(interaction) and await _require_admin(interaction, action)


async def _require_owner(interaction: discord.Interaction, action: str = "do this") -> bool:
    """Require the bot owner; `action` completes the refusal ("Only the bot owner can <action>")."""
    return await _require(interaction, is_owner(interaction), f"Only the bot owner can {action}.")


async def _require_ask_access(interaction: discord.Interaction, bot: TranslateBot) -> bool:
    """Require a user the owner allowed to use /ask (the owner always may)."""
    return await _require(
        interaction, bot.ask_config.can_use(interaction.user.id),
        "You're not allowed to use this command. Ask the bot owner to add you with `/askallow`.",
    )


def _guild_id(interaction: discord.Interaction) -> int:
    """The server id, for commands that already passed a server check; raises RuntimeError in a DM."""
    if interaction.guild_id is None:
        raise RuntimeError("Guild ID required for a server-only command")
    return interaction.guild_id


def _on_demand_note(settings: GuildSettings) -> str:
    """The footnote for replies that switch auto-translation off: on-demand translation still works (`settings`:
    the server's snapshot, for its FORCE_TRANSLATE_EMOJI)."""
    emoji = settings.FORCE_TRANSLATE_EMOJI
    reaction = f", including the {emoji} reaction (which posts publicly)" if emoji else ""
    return f"-# This only affects auto-translation. Anyone can still translate these messages on demand{reaction}."


_SAVE_NOTE = "-# ⚠️ Couldn't save to disk: this lasts until the bot restarts."


def _save_note(*stores: Any) -> str:
    """The line to add to a reply after a store change: empty, or the warning when a store's last save failed.

    Pass every store the command changed; add it only to replies that report a change.
    """
    return f"\n{_SAVE_NOTE}" if any(store.unsaved for store in stores) else ""


_NO_ACCESS = "❌ Couldn't find that message, or you don't have access to it."


async def _readable_channel(interaction: discord.Interaction, channel_id: Optional[int]) -> Any:
    """The linked channel (default: the current one), but only if the invoking user can read its history.

    Channels missing from the cache (e.g. archived threads) are fetched; anything unresolvable counts as no access.
    """
    if not channel_id or channel_id == interaction.channel_id:
        return interaction.channel if _can_read(interaction.permissions) else None
    guild, user = interaction.guild, interaction.user
    if guild is None or not isinstance(user, discord.Member):
        return None
    try:
        channel = guild.get_channel_or_thread(channel_id) or await guild.fetch_channel(channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            return None
        permissions = channel.permissions_for(user)
    except (discord.HTTPException, discord.ClientException):
        return None
    if not _can_read(permissions):
        return None
    # Reading a private thread also takes membership, unless the user can manage threads.
    # discord.Thread has no member cache lookup, so membership is asked from Discord.
    needs_membership = getattr(channel, "type", None) == discord.ChannelType.private_thread and not permissions.manage_threads
    if not needs_membership:
        return channel
    try:
        await channel.fetch_member(user.id)
    except discord.HTTPException:
        return None
    return channel


def _can_read(permissions: discord.Permissions) -> bool:
    """Reading a message by link needs both View Channel and Read Message History."""
    return permissions.view_channel and permissions.read_message_history


async def _fetch_linked_message(interaction: discord.Interaction, link: str) -> Optional[discord.Message]:
    """Fetch the message a link or ID points to. Sends the error itself (interaction must be deferred)."""
    parsed = _parse_message_link(link)
    if parsed is None:
        await _followup(interaction, content="❌ Couldn't find a message ID in that link.")
        return None
    channel_id, message_id = parsed
    channel = await _readable_channel(interaction, channel_id)
    try:
        if channel is not None:
            return await channel.fetch_message(message_id)
    except discord.HTTPException:
        pass
    await _followup(interaction, content=_NO_ACCESS)
    return None
