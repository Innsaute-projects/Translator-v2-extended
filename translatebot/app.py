"""Entry point: load and check the config, build the bot, register commands and run."""

import sys

from translatebot.bot.core import TranslateBot
from translatebot.commands import register_commands
from translatebot.config import TOKEN, load_config, logger


def main() -> None:
    errors = load_config()
    if errors:
        for error in errors:
            logger.error("Config error: %s", error)
        sys.exit(1)
    bot = TranslateBot()
    register_commands(bot)
    bot.run(TOKEN)
