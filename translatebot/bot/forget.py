"""Clean-up listeners: data of a server the bot has left, and of a channel or thread that was deleted, is deleted.

Registered with `register(bot)` (commands/__init__.py). They sit beside the bot's own handlers: the bot's
on_guild_remove only revokes the activation, this one deletes everything else too (decisions.md W3-4, W3-5).
"""

import discord

from translatebot.bot.core import TranslateBot
from translatebot.config import logger


def _guild_stores(bot: TranslateBot) -> list:
    """The stores that keep data per server (each has `forget_guild` and `known_guilds`)."""
    return [bot.auth, bot.auto_translate, bot.glossary, bot.mute, bot.stats, bot.guild_config]


def forget_guild(bot: TranslateBot, guild_id: int) -> None:
    """Delete everything stored for one server: activation, settings, auto-translate channels and exclusions,
    glossary, mutes and stats."""
    forgotten = [type(store).__name__ for store in _guild_stores(bot) if store.forget_guild(guild_id)]
    if forgotten:
        logger.info("Deleted the data of guild %s (%s).", guild_id, ", ".join(forgotten))


def forget_channel(bot: TranslateBot, guild_id: int, channel_id: int) -> None:
    """Delete what a server's settings say about a deleted channel or thread: its auto-translate override and
    exclusion, and its own TRANSLATIONS_CHANNEL_ID / LOG_CHANNEL_ID value if it names this channel."""
    changed = bot.auto_translate.forget_channel(guild_id, channel_id)
    cleared = bot.guild_config.forget_channel(guild_id, channel_id)
    if changed or cleared:
        logger.info("Deleted the settings of channel %s in guild %s%s.", channel_id, guild_id,
                    f" (cleared {', '.join(cleared)})" if cleared else "")


def forget_stale(bot: TranslateBot) -> None:
    """At startup: delete the data of every server the bot is no longer in (it may have been removed while it was
    off) and drop mutes that have run out. Does nothing for the servers when the bot reports none at all, which
    is more likely a connection problem than an empty bot."""
    joined = {guild.id for guild in bot.guilds}
    if joined:
        known = set().union(*(store.known_guilds() for store in _guild_stores(bot)))
        for guild_id in sorted(known - joined):
            forget_guild(bot, guild_id)
    dropped = bot.mute.drop_expired()
    if dropped:
        logger.info("Dropped %d expired mute(s).", dropped)


def register(bot: TranslateBot) -> None:
    """Add the clean-up listeners to the bot (call once)."""
    startup_done = False

    async def on_ready() -> None:
        nonlocal startup_done
        if startup_done:  # on_ready fires again on every reconnect
            return
        startup_done = True
        try:
            forget_stale(bot)
        except Exception as exc:
            logger.exception("Startup clean-up failed: %s", exc)

    async def on_guild_remove(guild: discord.Guild) -> None:
        forget_guild(bot, guild.id)

    async def on_guild_channel_delete(channel: discord.abc.GuildChannel) -> None:
        forget_channel(bot, channel.guild.id, channel.id)

    async def on_raw_thread_delete(payload: discord.RawThreadDeleteEvent) -> None:
        forget_channel(bot, payload.guild_id, payload.thread_id)

    bot.add_listener(on_ready, "on_ready")
    bot.add_listener(on_guild_remove, "on_guild_remove")
    bot.add_listener(on_guild_channel_delete, "on_guild_channel_delete")
    bot.add_listener(on_raw_thread_delete, "on_raw_thread_delete")
