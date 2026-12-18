"""Admin commands: error handler, /password, /status, /config."""

import hmac
import time
from types import SimpleNamespace
from typing import Any, List, Optional

import discord
from discord import app_commands
from dotenv import dotenv_values, set_key, unset_key

from translatebot.bot.core import TranslateBot
from translatebot.bot.embeds import _followup
from translatebot.commands.helpers import (
    _SAVE_NOTE, _guild_id, _require, _require_activated, _require_guild, _require_owner, _save_note, is_admin, is_owner,
)
from translatebot.config import (
    CHANNEL_SETTINGS,
    ENV_FILE,
    MASTER_PASSWORD,
    PASSWORD_ATTEMPT_COOLDOWN,
    SETTINGS,
    GuildSettings,
    Setting,
    cfg,
    config_problems,
    display_value,
    logger,
)

_SERVER_NOTE = "\n-# This setting applies to this server only."
_GLOBAL_NOTE = "\n-# This setting is bot-wide — it affects every server."
_SERVER_DENIED = "Only the server owner, an administrator or the bot owner can view or change this server's settings."
_SOURCE_LABELS = {"server": "this server", "global": "bot-wide", "default": "default"}


def _shown_value(interaction: discord.Interaction, setting: Setting, value: Any, source: str) -> str:
    """A value as /config shows it in a server. A bot-wide channel is a channel of the bot owner's server, so its ID is
    shown to the bot owner only (decisions.md W2-10)."""
    if source == "global" and setting.key in CHANNEL_SETTINGS and value and not is_owner(interaction):
        return "(hidden)"
    return display_value(value)


def register(bot: TranslateBot) -> None:
    """Add the command error handler, /password, /status and /config to bot.tree."""
    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
        """Answer every failed command, so nobody is left with "did not respond" or a stuck "thinking…"."""
        name = getattr(interaction.command, "name", "unknown")
        if isinstance(error, app_commands.TransformerError):
            logger.warning("Command %s got an unusable option: %s", name, error)
            text = "❌ I couldn't use one of those options (for example an archived thread or a member who left)."
        else:
            logger.error("Command %s failed", name, exc_info=error)
            text = "❌ Something went wrong with that command. Please try again in a moment."
        if interaction.response.is_done():
            await _followup(interaction, content=text)
            return
        try:
            await interaction.response.send_message(text, ephemeral=True)
        except discord.HTTPException as exc:
            logger.error("Failed to report a command error: %s", exc)

    @bot.tree.command(name="password", description="Owner only. Activate a server with the master password.")
    @app_commands.describe(password="The master password")
    async def password_command(interaction: discord.Interaction, password: str):
        if not await _require_guild(interaction) or not await _require_owner(interaction, "activate servers"):
            return
        now = time.monotonic()
        if now - bot.password_cooldowns.get(interaction.user.id, float("-inf")) < PASSWORD_ATTEMPT_COOLDOWN:
            await interaction.response.send_message(
                f"⏱️ Please wait {PASSWORD_ATTEMPT_COOLDOWN}s between attempts.", ephemeral=True
            )
            return
        # Recorded before the password is checked, so every attempt (right or wrong) waits out the cooldown:
        # this throttles guessing.
        bot.password_cooldowns[interaction.user.id] = now

        if not hmac.compare_digest(password.encode("utf-8"), MASTER_PASSWORD.encode("utf-8")):
            await interaction.response.send_message("❌ Incorrect password.", ephemeral=True)
        elif bot.auth.is_authorized(_guild_id(interaction)):
            await interaction.response.send_message("This server is already activated.", ephemeral=True)
        else:
            bot.auth.authorize(_guild_id(interaction))
            await interaction.response.send_message(
                "✅ This server is now activated. Mods can now use bot commands." + _save_note(bot.auth)
            )

    @bot.tree.command(name="status", description="Check whether this server is activated.")
    async def status_command(interaction: discord.Interaction):
        if not await _require_guild(interaction):
            return
        if bot.auth.is_authorized(_guild_id(interaction)):
            text = "This server is activated. Translations are running."
        else:
            text = "This server is NOT activated. The bot owner must use `/password` to activate."
        await interaction.response.send_message(text, ephemeral=True)

    config_group = app_commands.Group(name="config", description="View or change the bot's settings for this server.")

    async def key_autocomplete(interaction: discord.Interaction, current: str) -> List[app_commands.Choice[str]]:
        """The settings to pick from while typing a `key`: "KEY: description", matched on key or description."""
        needle = current.strip().lower()
        return [
            app_commands.Choice(name=f"{setting.key}: {setting.description}", value=setting.key)
            for setting in SETTINGS.values()
            if needle in setting.key.lower() or needle in setting.description.lower()
        ][:25]

    async def _setting_for(interaction: discord.Interaction, typed: str) -> Optional[Setting]:
        """The setting named by what was typed in a `key` option: trimmed, case does not matter, and a pasted picker
        entry "KEY: description" counts as KEY. None (after answering the user) when there is no such setting."""
        name = typed.split(":", 1)[0].strip()
        setting = SETTINGS.get(name.upper())
        if setting is None:
            await interaction.response.send_message(f"❌ Unknown setting `{name[:100]}`.", ephemeral=True)
        return setting
    scope_choices = [app_commands.Choice(name="server", value="server"), app_commands.Choice(name="global", value="global")]

    async def _bot_wide_change(interaction: discord.Interaction, setting: Setting,
                               scope: Optional[app_commands.Choice[str]]) -> Optional[bool]:
        """Whether a set/reset is bot-wide: always for a `global` setting, else when `scope:global` is chosen.
        None (after answering the user) when it is refused: a `server` setting has no bot-wide value, and only the
        bot owner changes bot-wide values; a server's own values take its owner, an administrator or the bot owner."""
        bot_wide = setting.scope == "global" or (scope is not None and scope.value == "global")
        if bot_wide and setting.scope == "server":
            await interaction.response.send_message(
                f"❌ `{setting.key}` is set per server; it has no bot-wide value.", ephemeral=True)
            return None
        if bot_wide:
            what = setting.key if setting.scope == "global" else f"the bot-wide {setting.key}"
            allowed = await _require_owner(interaction, f"change {what}")
        else:
            allowed = await _require(interaction, is_admin(interaction) or is_owner(interaction), _SERVER_DENIED)
        return bot_wide if allowed else None

    async def _refuse(interaction: discord.Interaction, setting: Setting, reason: Any) -> None:
        """Answer that `reason` makes the value invalid for `setting`, followed by its description."""
        await interaction.response.send_message(
            f"❌ Invalid value for `{setting.key}`: {reason}\n-# {setting.description}", ephemeral=True)

    def _problems_with(settings: Any, setting: Setting, value: Any) -> str:
        """The cross-setting problems `settings` would have with `value` for `setting` ("" if none)."""
        if isinstance(settings, GuildSettings):
            candidate = settings.with_value(setting.key, value)
        else:
            candidate = SimpleNamespace(**vars(settings))
            setattr(candidate, setting.key, value)
        return "; ".join(config_problems(candidate))

    def _broken_servers(setting: Setting, value: Any) -> str:
        """For a bot-wide change: the refusal when a server with its own values would break a cross-setting rule
        once it inherits `value` ("" if none would). Servers without overrides have the global values, which the
        caller checks itself. Only activated servers the bot is in count: a server it left, or one not activated,
        keeps its stored values but never blocks a bot-wide change."""
        broken = []
        for gid in sorted(int(gid) for gid in bot.guild_config.dump()["guilds"]):
            if not bot.auth.is_authorized(gid) or bot.get_guild(gid) is None:
                continue
            settings = bot.settings_for(gid)
            if settings.source(setting.key) == "server":
                continue  # its own value stays
            problems = _problems_with(settings, setting, value)
            if problems:
                broken.append(f"server {gid} ({problems})")
        if not broken:
            return ""
        whose = "its own value" if len(broken) == 1 else "their own values"
        return f"❌ That would break the settings of {', '.join(broken)}. Change or reset {whose} first."

    def _check_channel(interaction: discord.Interaction, setting: Setting, value: Any) -> None:
        """A server's own channel setting must name a text (or announcement) channel of that server (ValueError
        otherwise). discord.TextChannel covers both kinds; voice, stage and forum channels are refused."""
        if setting.key not in CHANNEL_SETTINGS or value is None:
            return
        channel = interaction.guild.get_channel(value) if interaction.guild is not None else None
        if not isinstance(channel, discord.TextChannel):
            raise ValueError("must be a text channel of this server")

    def _write_env(key: str, raw: Optional[str]) -> str:
        """Keep a bot-wide value in .env as typed (None removes its line); the save note if that fails."""
        try:
            if raw is not None:
                ENV_FILE.touch(exist_ok=True)
                set_key(str(ENV_FILE), key, raw)
            elif ENV_FILE.exists() and key in dotenv_values(ENV_FILE, interpolate=False):
                unset_key(str(ENV_FILE), key)
        except Exception as exc:
            logger.error("Failed to persist %s to .env: %s", key, exc)
            return f"\n{_SAVE_NOTE}"
        return ""

    @config_group.command(name="show", description="Show this server's settings and where each value comes from.")
    @app_commands.describe(key="One setting to show (leave empty for all)")
    @app_commands.autocomplete(key=key_autocomplete)
    async def config_show(interaction: discord.Interaction, key: Optional[str] = None):
        if not await _require_activated(interaction, bot):
            return
        if not await _require(interaction, is_admin(interaction) or is_owner(interaction), _SERVER_DENIED):
            return
        chosen = None
        if key is not None:
            chosen = await _setting_for(interaction, key)
            if chosen is None:
                return
        settings = bot.settings_for(_guild_id(interaction))
        owner = is_owner(interaction)

        def describe(setting: Setting) -> str:
            source = settings.source(setting.key)
            text = f"`{_shown_value(interaction, setting, getattr(settings, setting.key), source)}` · {_SOURCE_LABELS[source]}"
            if setting.scope == "global":
                text += " · bot owner only"
            elif owner and setting.scope == "guild" and settings.source(setting.key) == "server":
                text += f" (bot-wide: `{display_value(getattr(cfg, setting.key))}`)"
            return text

        if chosen is not None:
            await interaction.response.send_message(
                f"`{chosen.key}`: {describe(chosen)}\n-# {chosen.description}", ephemeral=True)
            return
        embed = discord.Embed(title="Settings for this server", color=discord.Color.blurple())
        for setting in SETTINGS.values():
            embed.add_field(name=setting.key, value=f"{describe(setting)}\n*{setting.description}*", inline=False)
        embed.set_footer(text="Change one with /config set; /config reset goes back to the inherited value.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @config_group.command(name="set", description="Change a setting for this server (bot-wide: bot owner only).")
    @app_commands.describe(
        key="Setting to change", value="New value",
        scope="server (default): this server only; global: every server (bot owner only)",
    )
    @app_commands.autocomplete(key=key_autocomplete)
    @app_commands.choices(scope=scope_choices)
    async def config_set(interaction: discord.Interaction, key: str, value: str,
                         scope: Optional[app_commands.Choice[str]] = None):
        if not await _require_activated(interaction, bot):
            return
        if not await _require(interaction, is_admin(interaction) or is_owner(interaction), _SERVER_DENIED):
            return
        if (setting := await _setting_for(interaction, key)) is None:
            return
        bot_wide = await _bot_wide_change(interaction, setting, scope)
        if bot_wide is None:
            return
        guild_id = _guild_id(interaction)
        try:
            parsed = setting.parse(value)
            if not bot_wide:
                _check_channel(interaction, setting, parsed)
            # A value can be valid alone but break a rule between settings; then nothing changes.
            problems = _problems_with(cfg if bot_wide else bot.settings_for(guild_id), setting, parsed)
            if problems:
                raise ValueError(problems)
            if not bot_wide:
                bot.guild_config.set(guild_id, setting.key, value)
        except ValueError as exc:
            await _refuse(interaction, setting, exc)
            return
        if bot_wide and (refusal := _broken_servers(setting, parsed)):
            await interaction.response.send_message(refusal, ephemeral=True)
            return

        if bot_wide:
            setattr(cfg, setting.key, parsed)
            # The .env keeps the value as typed; it is parsed again on the next start.
            note = _write_env(setting.key, value.strip()) + _GLOBAL_NOTE
        else:
            note = _save_note(bot.guild_config) + _SERVER_NOTE
        if setting.invalidates_cache:
            bot.bump_revision(None if bot_wide else guild_id)
        shown = display_value(parsed)
        logger.info("Config changed by %s in guild %s: %s = %s (%s)", interaction.user, guild_id, setting.key, shown,
                    "bot-wide" if bot_wide else "this server")
        await interaction.response.send_message(f"✅ `{setting.key}` updated to `{shown}`." + note, ephemeral=True)

    @config_group.command(name="reset", description="Go back to the inherited value (bot-wide: to the built-in default).")
    @app_commands.describe(
        key="Setting to reset",
        scope="server (default): drop this server's own value; global: back to the built-in default (bot owner only)",
    )
    @app_commands.autocomplete(key=key_autocomplete)
    @app_commands.choices(scope=scope_choices)
    async def config_reset(interaction: discord.Interaction, key: str,
                           scope: Optional[app_commands.Choice[str]] = None):
        if not await _require_activated(interaction, bot):
            return
        if not await _require(interaction, is_admin(interaction) or is_owner(interaction), _SERVER_DENIED):
            return
        if (setting := await _setting_for(interaction, key)) is None:
            return
        bot_wide = await _bot_wide_change(interaction, setting, scope)
        if bot_wide is None:
            return
        guild_id = _guild_id(interaction)
        if bot_wide:
            value = setting.parse_raw(None)
            source = "default"
        else:
            if setting.key not in bot.guild_config.overrides(guild_id):
                current = bot.settings_for(guild_id)
                source = current.source(setting.key)
                await interaction.response.send_message(
                    f"`{setting.key}` has no value of its own in this server; it uses the {_SOURCE_LABELS[source]} "
                    f"value `{_shown_value(interaction, setting, getattr(current, setting.key), source)}`.", ephemeral=True)
                return
            # What a server without its own value gets (the store's fallback rule decides it).
            inherited = bot.settings_for(None)
            value, source = getattr(inherited, setting.key), inherited.source(setting.key)
        problems = _problems_with(cfg if bot_wide else bot.settings_for(guild_id), setting, value)
        if problems:
            await interaction.response.send_message(f"❌ Can't reset `{setting.key}`: {problems}", ephemeral=True)
            return
        if bot_wide and (refusal := _broken_servers(setting, value)):
            await interaction.response.send_message(refusal, ephemeral=True)
            return

        if bot_wide:
            setattr(cfg, setting.key, value)
            note = _write_env(setting.key, None) + _GLOBAL_NOTE
        else:
            bot.guild_config.clear(guild_id, setting.key)
            note = _save_note(bot.guild_config) + _SERVER_NOTE
        if setting.invalidates_cache:
            bot.bump_revision(None if bot_wide else guild_id)
        shown = display_value(value)
        logger.info("Config reset by %s in guild %s: %s = %s (%s)", interaction.user, guild_id, setting.key, shown,
                    "bot-wide" if bot_wide else "this server")
        await interaction.response.send_message(
            f"✅ `{setting.key}` is back to the {_SOURCE_LABELS[source]} value "
            f"`{_shown_value(interaction, setting, value, source)}`." + note, ephemeral=True)

    bot.tree.add_command(config_group)
