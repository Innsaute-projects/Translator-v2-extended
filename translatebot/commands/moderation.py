"""Moderation commands: the /autotranslate group (server and channel settings, mutes)."""

from typing import List, Optional, Tuple, Union

import discord
from discord import app_commands

from translatebot.bot.core import TranslateBot
from translatebot.commands.helpers import _guild_id, _on_demand_note, _require_guild_admin, _save_note
from translatebot.text import _is_duration_shape, _parse_duration


def register(bot: TranslateBot) -> None:
    """Add the /autotranslate group (server, channel, exclude, mute, unmute, list) to bot.tree."""
    # --- moderation ---

    autotranslate_group = app_commands.Group(
        name="autotranslate", description="Mod only. Auto-translation settings: server, channel, mutes.",
    )
    on_off = [app_commands.Choice(name="on", value="on"), app_commands.Choice(name="off", value="off")]
    channel_choices = on_off + [app_commands.Choice(name="follow server", value="follow")]

    @autotranslate_group.command(name="server", description="Mod only. Turn auto-translation on or off for the whole server.")
    @app_commands.describe(enabled="Turn auto-translation on or off")
    @app_commands.choices(enabled=on_off)
    async def autotranslate_server(interaction: discord.Interaction, enabled: app_commands.Choice[str]):
        if not await _require_guild_admin(interaction, "change auto-translate settings"):
            return
        turn_on = enabled.value == "on"
        bot.auto_translate.set_guild(_guild_id(interaction), turn_on)
        text = f"✅ Auto-translation is now **{_on_off(turn_on)}** server-wide.\n-# Per-channel overrides (if any) still apply."
        text += _save_note(bot.auto_translate)
        await interaction.response.send_message(text, ephemeral=True)

    @autotranslate_group.command(name="channel", description="Mod only. Turn auto-translation on or off for one channel.")
    @app_commands.describe(
        enabled="On or off for this channel, or follow server to drop its own setting",
        channel="A channel, forum or thread (default: this one; threads follow their channel unless set)",
    )
    @app_commands.choices(enabled=channel_choices)
    async def autotranslate_channel(
        interaction: discord.Interaction, enabled: app_commands.Choice[str],
        channel: Optional[Union[discord.TextChannel, discord.ForumChannel, discord.VoiceChannel, discord.Thread]] = None,
    ):
        if not await _require_guild_admin(interaction, "change auto-translate settings"):
            return
        target = channel or interaction.channel
        if enabled.value == "follow":
            guild_id = _guild_id(interaction)
            cleared = bot.auto_translate.clear_channel(guild_id, target.id)
            parent_id = getattr(target, "parent_id", None)
            value = _on_off(bot.auto_translate.is_enabled(guild_id, target.id, parent_id))
            # A thread follows its channel when that has a setting of its own, else the server.
            follows = (f"<#{parent_id}>" if parent_id is not None and parent_id in dict(bot.auto_translate.settings(guild_id)[1])
                       else "the server setting")
            if cleared:
                text = f"✅ {target.mention} now follows {follows} (**{value}**)." + _save_note(bot.auto_translate)
            else:
                text = f"ℹ️ {target.mention} has no setting of its own; it already follows {follows} (**{value}**)."
            await interaction.response.send_message(text, ephemeral=True)
            return
        turn_on = enabled.value == "on"
        bot.auto_translate.set_channel(_guild_id(interaction), target.id, turn_on)
        await interaction.response.send_message(
            f"✅ Auto-translation is now **{_on_off(turn_on)}** in {target.mention}." + _save_note(bot.auto_translate),
            ephemeral=True,
        )

    @autotranslate_group.command(
        name="exclude", description="Mod only. Keep a channel's translations out of the shared translations channel.")
    @app_commands.describe(
        excluded="On: its translations post in the channel itself. Off: back to the translations channel",
        channel="A channel, forum or thread (default: this one; threads follow their channel)",
    )
    @app_commands.choices(excluded=on_off)
    async def autotranslate_exclude(
        interaction: discord.Interaction, excluded: app_commands.Choice[str],
        channel: Optional[Union[discord.TextChannel, discord.ForumChannel, discord.VoiceChannel, discord.Thread]] = None,
    ):
        if not await _require_guild_admin(interaction, "change auto-translate settings"):
            return
        guild_id = _guild_id(interaction)
        target = channel or interaction.channel
        parent_id = getattr(target, "parent_id", None)  # a thread follows its parent channel
        own = target.id in bot.auto_translate.excluded_channels(guild_id)
        changed = False
        via_parent = parent_id is not None and bot.auto_translate.is_excluded(guild_id, parent_id)
        if getattr(target, "type", None) == discord.ChannelType.private_thread:
            text = f"ℹ️ {target.mention} is a private thread, so its translations always post in the thread."
        elif excluded.value == "on":
            # A thread under an excluded parent still gets its own entry, so un-excluding the parent later keeps it out.
            if own:
                text = f"ℹ️ {target.mention} is already excluded from the translations channel."
            else:
                bot.auto_translate.set_excluded(guild_id, target.id, True)
                text = (f"✅ {target.mention} is now **excluded** from the translations channel: "
                        "its translations post in the channel itself.")
                changed = True
        elif own or via_parent:
            if own:
                bot.auto_translate.set_excluded(guild_id, target.id, False)
            if via_parent:
                text = (f"ℹ️ {target.mention} follows <#{parent_id}>, which is excluded from the translations channel, "
                        "so its translations still post in the thread.")
            else:
                text = f"✅ {target.mention} is **no longer excluded** from the translations channel."
                changed = True
        else:
            text = f"ℹ️ {target.mention} isn't excluded from the translations channel."
        if changed and bot.settings_for(guild_id).OUTPUT_MODE != "dedicated_channel":
            text += "\n-# No translations channel is in use right now, so this takes effect once one is set."
        if changed:
            text += _save_note(bot.auto_translate)
        await interaction.response.send_message(text, ephemeral=True)

    @autotranslate_group.command(name="mute", description="Mod only. Mute a user's auto-translation for a duration (or indefinitely).")
    @app_commands.describe(user="The user to mute", duration="Duration (e.g. 30m, 2h, 7d; at most 365d). Leave empty for indefinite.")
    async def autotranslate_mute(interaction: discord.Interaction, user: discord.Member, duration: Optional[str] = None):
        if not await _require_guild_admin(interaction):
            return
        seconds = _parse_duration(duration) if duration else None
        if duration and seconds is None:
            if _is_duration_shape(duration):
                text = "❌ Duration must be between 1s and 365d. Leave it empty to mute indefinitely."
            else:
                text = "❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`."
            await interaction.response.send_message(text, ephemeral=True)
            return
        guild_id = _guild_id(interaction)
        bot.mute.mute(guild_id, user.id, seconds)
        length = f"for {duration}" if duration else "indefinitely"
        note = _on_demand_note(bot.settings_for(guild_id))
        await interaction.response.send_message(
            f"✅ {user.mention}'s auto-translation is muted {length}.\n{note}" + _save_note(bot.mute),
            ephemeral=True,
        )

    @autotranslate_group.command(name="unmute", description="Mod only. Unmute a user's auto-translation.")
    @app_commands.describe(user="The user to unmute")
    async def autotranslate_unmute(interaction: discord.Interaction, user: discord.Member):
        if not await _require_guild_admin(interaction):
            return
        if bot.mute.unmute(_guild_id(interaction), user.id):
            text = f"✅ {user.mention}'s auto-translation is unmuted." + _save_note(bot.mute)
        else:
            text = f"{user.mention} was not muted."
        await interaction.response.send_message(text, ephemeral=True)

    @autotranslate_group.command(name="list", description="Mod only. Show the server and channel auto-translate settings and who is muted.")
    async def autotranslate_list(interaction: discord.Interaction):
        if not await _require_guild_admin(interaction):
            return
        guild_id = _guild_id(interaction)
        server_on, overrides = bot.auto_translate.settings(guild_id)
        channels = [f"<#{cid}>: **{_on_off(on)}**" for cid, on in overrides]
        muted = [(uid, f" (until <t:{int(expiry)}:R>)" if expiry else " (indefinitely)") for uid, expiry in bot.mute.active(guild_id)]
        embed = discord.Embed(title="Auto-translate status", color=discord.Color.blurple())
        embed.add_field(name="Server-wide", value=f"**{_on_off(server_on)}**", inline=False)
        embed.add_field(name=f"Channel overrides ({len(channels)})", value=_field_value(channels), inline=False)
        excluded = [f"<#{cid}>" for cid in bot.auto_translate.excluded_channels(guild_id)]
        if excluded:
            embed.add_field(
                name=f"Excluded from the translations channel ({len(excluded)})", value=_field_value(excluded), inline=False)
        embed.add_field(name=f"Muted by a mod ({len(muted)})", value=_user_list(interaction.guild, muted), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    bot.tree.add_command(autotranslate_group)


def _on_off(enabled: bool) -> str:
    """"ON" or "OFF" as /autotranslate shows a switch."""
    return "ON" if enabled else "OFF"


def _user_list(guild: discord.Guild, entries: List[Tuple[int, str]]) -> str:
    """One embed field of /autotranslate list: a mention (or the id, if not a member) plus suffix per user."""
    lines = []
    for uid, suffix in entries:
        member = guild.get_member(uid)
        lines.append((member.mention if member else f"`{uid}` (left server)") + suffix)
    return _field_value(lines)


def _field_value(lines: List[str]) -> str:
    """The lines as one embed field value, "*(none)*" if empty. A list that doesn't fit in 1000 characters (embed
    field values are limited to 1024) shows whole lines, then "…and N more" for the ones left out."""
    listing = "\n".join(lines) or "*(none)*"
    if len(listing) <= 1000:
        return listing
    shown: List[str] = []
    length = 0
    for line in lines:
        if length + len(line) + 1 > 980:  # keeps room for the "…and N more" line
            break
        shown.append(line)
        length += len(line) + 1
    return "\n".join(shown + [f"…and {len(lines) - len(shown)} more"])
