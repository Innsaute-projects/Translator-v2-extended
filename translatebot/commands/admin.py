"""Admin commands: error handler, /password, /status, /config."""

import hmac
import time
from typing import Optional

import discord
from discord import app_commands
from dotenv import set_key

from translatebot.bot.core import TranslateBot
from translatebot.bot.embeds import _followup
from translatebot.commands.helpers import (
    _guild_id, _require_activated, _require_admin, _require_guild, _require_owner, _save_note,
)
from translatebot.config import (
    ENV_FILE,
    MASTER_PASSWORD,
    PASSWORD_ATTEMPT_COOLDOWN,
    SETTINGS,
    cfg,
    config_problems,
    display_setting,
    logger,
)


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

    @bot.tree.command(name="config", description="View or change bot configuration. Some settings are owner-only.")
    @app_commands.describe(key="Setting to view or change", value="New value (leave empty to view current)")
    @app_commands.choices(key=[app_commands.Choice(name=key, value=key) for key in SETTINGS])
    async def config_command(interaction: discord.Interaction, key: app_commands.Choice[str], value: Optional[str] = None):
        if not await _require_activated(interaction, bot):
            return
        setting = SETTINGS[key.value]
        if setting.owner_only:
            allowed = await _require_owner(interaction, f"change {setting.key}")
        else:
            allowed = await _require_admin(interaction, "change bot configuration")
        if not allowed:
            return

        if value is None:
            await interaction.response.send_message(
                f"`{setting.key}` is currently: `{display_setting(setting)}`", ephemeral=True
            )
            return

        previous = getattr(cfg, setting.key)
        try:
            setattr(cfg, setting.key, setting.parse(value))
            # A value can be valid alone but break a rule between settings; then the old value is restored.
            problems = config_problems()
            if problems:
                raise ValueError("; ".join(problems))
        except ValueError as exc:
            setattr(cfg, setting.key, previous)
            await interaction.response.send_message(f"❌ Invalid value for `{setting.key}`: {exc}", ephemeral=True)
            return

        if setting.invalidates_cache:
            bot.bump_revision()
        try:
            # The .env keeps the value as typed; it is parsed again on the next start.
            ENV_FILE.touch(exist_ok=True)
            set_key(str(ENV_FILE), setting.key, value.strip())
        except Exception as exc:
            logger.error("Failed to persist %s to .env: %s", setting.key, exc)

        shown = display_setting(setting)
        logger.info("Config changed by %s in guild %s: %s = %s", interaction.user, interaction.guild_id, setting.key, shown)
        await interaction.response.send_message(
            f"✅ `{setting.key}` updated to `{shown}`.\n-# This setting is bot-wide — it affects every server.", ephemeral=True
        )

