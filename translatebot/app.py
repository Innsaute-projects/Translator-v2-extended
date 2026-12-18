"""Entry point: load and check the config, build the bot, register commands and run."""

import sys

from translatebot.bot.core import TranslateBot
from translatebot.commands import register_commands
from translatebot.config import TOKEN, load_config, logger


def main() -> None:
    """Start the bot; exit with status 1 after logging each problem if the configuration is invalid."""
    errors = load_config()
    if errors:
        for error in errors:
            logger.error("Config error: %s", error)
        sys.exit(1)
    bot = TranslateBot()
    register_commands(bot)
    bot.run(TOKEN, log_handler=None)  # config.py already logs to stdout; discord.py adding its own would print lines twice
