"""Moderation commands: auto-translate, mute, lock and opt-out."""

from typing import List, Optional, Tuple, Union

import discord
from discord import app_commands

from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import _guild_id, _on_demand_note, _require_guild, _require_guild_admin
from translatebot.text import _parse_duration


def register(bot: TranslateBot) -> None:
    """Add the auto-translate, mute, lock and /notme commands to bot.tree."""
    # --- moderation ---

    @bot.tree.command(name="autotranslate", description="Mod only. Toggle auto-translation for the whole server or a specific channel.")
    @app_commands.describe(enabled="Turn auto-translation on or off", channel="Optional: a specific channel, forum or thread (threads follow their channel unless set)")
    @app_commands.choices(enabled=[app_commands.Choice(name="on", value="on"), app_commands.Choice(name="off", value="off")])
    async def autotranslate_command(
        interaction: discord.Interaction, enabled: app_commands.Choice[str],
        channel: Optional[Union[discord.TextChannel, discord.ForumChannel, discord.VoiceChannel, discord.Thread]] = None,
    ):
        if not await _require_guild_admin(interaction, "change auto-translate settings"):
            return
        turn_on = enabled.value == "on"
        state = "ON" if turn_on else "OFF"
        if channel:
            bot.auto_translate.set_channel(_guild_id(interaction), channel.id, turn_on)
            text = f"✅ Auto-translation is now **{state}** in {channel.mention}."
        else:
            bot.auto_translate.set_guild(_guild_id(interaction), turn_on)
            text = f"✅ Auto-translation is now **{state}** server-wide.\n-# Per-channel overrides (if any) still apply."
        await interaction.response.send_message(text, ephemeral=True)

    @bot.tree.command(name="translatemute", description="Mod only. Mute a user's auto-translation for a duration (or indefinitely).")
    @app_commands.describe(user="The user to mute", duration="Duration (e.g. 30m, 2h, 7d). Leave empty for indefinite.")
    async def translatemute_command(interaction: discord.Interaction, user: discord.Member, duration: Optional[str] = None):
        if not await _require_guild_admin(interaction):
            return
        seconds = _parse_duration(duration) if duration else None
        if duration and seconds is None:
            await interaction.response.send_message("❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`.", ephemeral=True)
            return
        guild_id = _guild_id(interaction)
        was_locked = bot.notme.set_locked(guild_id, user.id, False)
        bot.mute.mute(guild_id, user.id, seconds)
        length = f"for {duration}" if duration else "indefinitely"
        unlocked = " Their lock was removed." if was_locked else ""
        await interaction.response.send_message(
            f"✅ {user.mention}'s auto-translation is muted {length}.{unlocked}\n{_on_demand_note()}", ephemeral=True
        )

    @bot.tree.command(name="translatelock", description="Mod only. Always auto-translate a user, overriding /notme. Run again to unlock.")
    @app_commands.describe(user="The user to lock or unlock")
    async def translatelock_command(interaction: discord.Interaction, user: discord.Member):
        if not await _require_guild_admin(interaction):
            return
        guild_id = _guild_id(interaction)
        if bot.notme.set_locked(guild_id, user.id, False):
            text = f"✅ {user.mention}'s auto-translation is unlocked. They can use `/notme` again."
        else:
            was_muted = bot.mute.unmute(guild_id, user.id)
            bot.notme.set_locked(guild_id, user.id, True)
            unmuted = " Their mute was lifted." if was_muted else ""
            text = f"🔒 {user.mention}'s messages will always be auto-translated; `/notme` won't turn it off.{unmuted}"
        await interaction.response.send_message(text, ephemeral=True)

    @bot.tree.command(name="translateunmute", description="Mod only. Unmute a user's auto-translation.")
    @app_commands.describe(user="The user to unmute")
    async def translateunmute_command(interaction: discord.Interaction, user: discord.Member):
        if not await _require_guild_admin(interaction):
            return
        if bot.mute.unmute(_guild_id(interaction), user.id):
            text = f"✅ {user.mention}'s auto-translation is unmuted."
        else:
            text = f"{user.mention} was not muted."
        await interaction.response.send_message(text, ephemeral=True)

    @bot.tree.command(name="notme", description="Opt your own messages out of (or back into) auto-translation.")
    async def notme_command(interaction: discord.Interaction):
        if not await _require_guild(interaction):
            return
        guild_id = _guild_id(interaction)
        if bot.mute.is_muted(guild_id, interaction.user.id):
            text = "❌ A mod has muted your auto-translation. You can't use `/notme` while muted."
        elif bot.notme.is_locked(guild_id, interaction.user.id):
            text = "❌ A mod has locked auto-translation on for your messages, so `/notme` can't turn it off."
        elif bot.notme.toggle(guild_id, interaction.user.id):
            text = f"✅ Your messages will no longer be auto-translated.\n{_on_demand_note()}"
        else:
            text = "✅ Auto-translation is back on for your messages."
        await interaction.response.send_message(text, ephemeral=True)

    @bot.tree.command(name="notmelist", description="Mod only. List who has opted out with /notme, is locked in, or is muted.")
    async def notmelist_command(interaction: discord.Interaction):
        if not await _require_guild_admin(interaction):
            return
        guild_id = _guild_id(interaction)
        opted_out = [(uid, "") for uid in bot.notme.user_ids(guild_id)]
        locked = [(uid, "") for uid in bot.notme.locked_user_ids(guild_id)]
        muted = [(uid, f" (until <t:{int(expiry)}:R>)" if expiry else " (indefinitely)") for uid, expiry in bot.mute.active(guild_id)]
        embed = discord.Embed(title="/notme status", color=discord.Color.blurple())
        embed.add_field(name=f"Opted out with /notme ({len(opted_out)})", value=_user_list(interaction.guild, opted_out), inline=False)
        embed.add_field(name=f"Locked on by a mod ({len(locked)})", value=_user_list(interaction.guild, locked), inline=False)
        embed.add_field(name=f"Muted by a mod ({len(muted)})", value=_user_list(interaction.guild, muted), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


def _user_list(guild: discord.Guild, entries: List[Tuple[int, str]]) -> str:
    """One embed field of /notmelist: a mention (or the id, if not a member) plus suffix per user, capped near 1000 chars."""
    lines = []
    for uid, suffix in entries:
        member = guild.get_member(uid)
        lines.append((member.mention if member else f"`{uid}` (left server)") + suffix)
    listing = "\n".join(lines) or "*(none)*"
    # Embed field values are limited to 1024 characters.
    return listing if len(listing) <= 1000 else listing[:1000] + f"\n…and {len(entries)} total"
