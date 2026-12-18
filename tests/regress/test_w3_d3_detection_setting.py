"""W3-D3: DETECTION_TARGET_CONFIDENCE (default 0.05, 0-1) replaces LANGDETECT_CONFIDENCE_THRESHOLD; a server's stored
value of the old key is dropped quietly (one info line, no .bad copy); an old key left in .env is ignored."""
import json
import logging

from translatebot import config
from translatebot.config import SETTINGS, cfg
from translatebot.stores.guild_config import GuildConfigStore

SERVER_NOTE = "\n-# This setting applies to this server only."


def test_the_setting_replaces_the_old_one():
    assert "LANGDETECT_CONFIDENCE_THRESHOLD" not in SETTINGS
    setting = SETTINGS["DETECTION_TARGET_CONFIDENCE"]
    assert (setting.default, setting.scope, setting.parse("0.3")) == ("0.05", "guild", 0.3)


def test_a_stored_old_key_is_dropped_on_load(data_dir, caplog):
    path = data_dir / "guild_config.json"
    path.write_text(json.dumps({"migrated_env": True, "guilds": {
        "111": {"LANGDETECT_CONFIDENCE_THRESHOLD": "0.6", "MIN_TEXT_LENGTH": "3"},
        "222": {"LANGDETECT_CONFIDENCE_THRESHOLD": "0.9"}}}), encoding="utf-8")
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        store = GuildConfigStore()
    assert store.overrides(111) == {"MIN_TEXT_LENGTH": "3"} and store.overrides(222) == {}
    dropped = [r for r in caplog.records if "LANGDETECT_CONFIDENCE_THRESHOLD" in r.getMessage()]
    assert [r.levelno for r in dropped] == [logging.INFO]
    assert list(data_dir.glob("guild_config.json.*.bad")) == []
    assert store.save()
    assert "LANGDETECT" not in path.read_text(encoding="utf-8")


def test_an_old_key_in_env_is_ignored(monkeypatch):
    monkeypatch.setenv("LANGDETECT_CONFIDENCE_THRESHOLD", "not a number")
    assert config.load_config() == []
    assert cfg.DETECTION_TARGET_CONFIDENCE == 0.05


async def test_config_sets_it_per_server(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("config set", interaction, key="DETECTION_TARGET_CONFIDENCE", value="0.2")
    assert interaction.last.content == "✅ `DETECTION_TARGET_CONFIDENCE` updated to `0.2`." + SERVER_NOTE
    assert flow_bot.settings_for(222).DETECTION_TARGET_CONFIDENCE == 0.2
    assert flow_bot.settings_for(111).DETECTION_TARGET_CONFIDENCE == 0.05
    refused = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("config set", refused, key="DETECTION_TARGET_CONFIDENCE", value="2")
    assert refused.last.content == ("❌ Invalid value for `DETECTION_TARGET_CONFIDENCE`: must be between 0.0 and 1.0\n"
                                    "-# Sensitivity, 0-1: higher translates more messages, lower fewer.")
