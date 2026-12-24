"""Slash and context-menu commands: register_commands wires every command group onto the bot."""

from translatebot.bot import forget
from translatebot.bot.core import TranslateBot
from translatebot.commands import admin, apikey, ask, glossary, moderation, postlock, stats, translate


def register_commands(bot: TranslateBot) -> None:
    """Add every slash command and the Translate menu to bot.tree (call once, before the bot starts)."""
    # The order does not matter: the sync fingerprint sorts the commands.
    admin.register(bot)
    apikey.register(bot)
    ask.register(bot)
    moderation.register(bot)
    postlock.register(bot)
    glossary.register(bot)
    stats.register(bot)
    translate.register(bot)
    forget.register(bot)  # clean-up listeners, not commands
