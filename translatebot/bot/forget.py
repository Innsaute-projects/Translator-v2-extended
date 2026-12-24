"""Clean-up listeners: data of a server the bot has left, and of a channel or thread that was deleted, is deleted.

Registered with `register(bot)` (commands/__init__.py). They sit beside the bot's own handlers: the bot's
on_guild_remove only revokes the activation, this one deletes everything else too (decisions.md W3-4, W3-5).
"""

import time
from typing import Optional

import discord

from translatebot.bot.core import TranslateBot
from translatebot.config import logger
from translatebot.stores.guild import MissingGuildStore

# How long a server with stored data must have been missing from the bot's server list, across startups, before its
# data is deleted by the startup clean-up (7 days). The list at startup can be partial (a Discord outage, servers
# still arriving), and a deletion cannot be undone, so one startup only records a server as missing. A real leave
# or kick (on_guild_remove) deletes at once.
FORGET_AFTER_SECONDS = 7 * 86400


def _guild_stores(bot: TranslateBot) -> list:
    """The stores that keep data per server (each has `forget_guild` and `known_guilds`)."""
    return [bot.auth, bot.auto_translate, bot.glossary, bot.mute, bot.stats, bot.guild_config, bot.post_locks.store]


def forget_guild(bot: TranslateBot, guild_id: int) -> None:
    """Delete everything stored for one server: activation, settings, auto-translate channels and exclusions,
    glossary, mutes, stats and post locks."""
    bot.missing_guilds.unmark(guild_id)
    forgotten = [type(store).__name__ for store in _guild_stores(bot) if store.forget_guild(guild_id)]
    if forgotten:
        logger.info("Deleted the data of guild %s (%s).", guild_id, ", ".join(forgotten))


def forget_channel(bot: TranslateBot, guild_id: int, channel_id: int) -> None:
    """Delete what a server's settings say about a deleted channel or thread: its auto-translate override and
    exclusion, its own TRANSLATIONS_CHANNEL_ID / LOG_CHANNEL_ID value if it names this channel, and its post locks."""
    changed = bot.auto_translate.forget_channel(guild_id, channel_id)
    unlocked = bot.post_locks.store.forget_channel(guild_id, channel_id)
    cleared = bot.guild_config.forget_channel(guild_id, channel_id)
    if changed or unlocked or cleared:
        logger.info("Deleted the settings of channel %s in guild %s%s.", channel_id, guild_id,
                    f" (cleared {', '.join(cleared)})" if cleared else "")


def forget_stale(bot: TranslateBot, now: Optional[float] = None) -> None:
    """At startup: drop mutes that have run out, and deal with the servers that have stored data but are not in
    `bot.guilds`. One that is first found missing is only recorded (with the time); one that has been missing since
    at least FORGET_AFTER_SECONDS has its data deleted; one that is back is unmarked. Servers are left alone when
    the bot reports none at all, which is more likely a connection problem than an empty bot."""
    now = time.time() if now is None else now
    dropped = bot.mute.drop_expired()
    if dropped:
        logger.info("Dropped %d expired mute(s).", dropped)
    joined = {guild.id for guild in bot.guilds}
    if not joined:
        return
    known = set().union(*(store.known_guilds() for store in _guild_stores(bot)))
    missing = known - joined
    for guild_id in set(bot.missing_guilds.since) - missing:
        bot.missing_guilds.unmark(guild_id)
    for guild_id in sorted(missing):
        since = bot.missing_guilds.since.get(guild_id)
        if since is None:
            bot.missing_guilds.mark(guild_id, now)
            logger.info("Guild %s has stored data but the bot is not in it; its data goes if that lasts 7 days.", guild_id)
        elif now - since >= FORGET_AFTER_SECONDS:
            forget_guild(bot, guild_id)


def register(bot: TranslateBot) -> None:
    """Add the clean-up listeners to the bot (call once)."""
    bot.missing_guilds = MissingGuildStore()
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
