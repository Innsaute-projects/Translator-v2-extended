"""Slash and context-menu commands: register_commands wires every command group onto the bot."""

from translatebot.bot.core import TranslateBot
from translatebot.commands import admin, apikey, ask, glossary, moderation, translate


def register_commands(bot: TranslateBot) -> None:
    """Add every slash command and the Translate menu to bot.tree (call once, before the bot starts)."""
    # Groups register in the original single-file order, so the command list Discord receives is unchanged.
    admin.register(bot)
    apikey.register(bot)
    ask.register(bot)
    moderation.register(bot)
    glossary.register(bot)
    translate.register(bot)
