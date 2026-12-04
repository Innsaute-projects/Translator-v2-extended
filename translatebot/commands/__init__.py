"""Slash and context-menu commands: register_commands wires every command group onto the bot."""

from translatebot.bot.core import TranslateBot
from translatebot.commands import admin, apikey, ask, glossary, moderation, translate


def register_commands(bot: TranslateBot) -> None:
    admin.register(bot)
    apikey.register(bot)
    ask.register(bot)
    moderation.register(bot)
    glossary.register(bot)
    translate.register(bot)
