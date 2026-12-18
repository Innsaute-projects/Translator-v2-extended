"""LOG-1 (decisions.md 2026-12-17, Q12): log lines were printed twice, because `bot.run` added discord.py's own
handler to the `discord` logger, whose records also reach the root handler config.py sets up."""
import logging

import discord

from translatebot import app


def test_starting_the_bot_adds_no_second_log_handler(monkeypatch, data_dir):
    async def no_login(self, *args, **kwargs):
        return None

    monkeypatch.setattr(discord.Client, "start", no_login)
    monkeypatch.setattr(app, "load_config", lambda: [])
    loggers = [logging.getLogger(), logging.getLogger("discord")]
    before = [list(logger.handlers) for logger in loggers]
    try:
        app.main()
        assert [logger.handlers for logger in loggers] == before
    finally:
        for logger, handlers in zip(loggers, before):
            logger.handlers[:] = handlers
