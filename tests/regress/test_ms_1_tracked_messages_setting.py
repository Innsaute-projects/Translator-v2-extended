"""MS-1 (accepted, decisions.md 2026-12-17): the remembered-message memory is shared by all servers; its size,
MAX_TRACKED_MESSAGES, can be raised from the environment."""
from translatebot import config
from translatebot.bot.core import TranslateBot


def test_the_size_comes_from_the_environment(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("MAX_TRACKED_MESSAGES", "20000")
    assert config._env_count("MAX_TRACKED_MESSAGES", 5000) == 20000
    assert config._ENV_PROBLEMS == {}


def test_a_size_below_1_keeps_the_default_and_is_named(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("MAX_TRACKED_MESSAGES", "0")
    assert config._env_count("MAX_TRACKED_MESSAGES", 5000) == 5000
    assert config.load_config() == ["MAX_TRACKED_MESSAGES must be at least 1, got 0"]


def test_the_bot_uses_the_configured_size(monkeypatch, make_bot):
    monkeypatch.setattr("translatebot.bot.core.MAX_TRACKED_MESSAGES", 7)
    bot = make_bot()
    assert isinstance(bot, TranslateBot)
    for memory in (bot._translated, bot._reaction_translated, bot._deleted, bot._posts):
        assert memory.limit == 7
