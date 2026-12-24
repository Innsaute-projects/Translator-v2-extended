"""The bot builds offline from fixtures/ and registers its commands."""
from translatebot.config import cfg, load_config


def test_fixture_config_loads():
    assert load_config() == []
    assert cfg.TARGET_LANGUAGE == "en"


def test_bot_builds_with_fixture_data(make_bot):
    bot = make_bot()
    assert bot.auth.is_authorized(111) and bot.auth.is_authorized(222)
    assert [k.name for k in bot.keys.keys] == ["key1", "key2"]
    # task 15 (decisions.md 23, 24, 26): the regrouped menu
    assert sorted(c.name for c in bot.tree.get_commands()) == [
        "Translate", "apikey", "ask", "askaccess", "askallow", "askreset", "asksystem", "askusage", "autotranslate",
        "config", "glossary", "password", "postlock", "stats", "status", "translate",
    ]
