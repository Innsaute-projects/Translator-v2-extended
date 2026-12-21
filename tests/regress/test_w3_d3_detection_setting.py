"""W3-D3, W4-D2 and W4-D6: DETECTION_SENSITIVITY (default 0, -3 to 3) replaces DETECTION_WORD_MARGIN, which had replaced
DETECTION_TARGET_CONFIDENCE and that LANGDETECT_CONFIDENCE_THRESHOLD; a server's stored value of an old key is dropped quietly (one info line, no .bad copy); an
old key left in .env is ignored."""
import json
import logging

import pytest

from translatebot import config
from translatebot.config import SETTINGS, cfg
from translatebot.stores.guild_config import GuildConfigStore

SERVER_NOTE = "\n-# This setting applies to this server only."
OLD_KEYS = ["LANGDETECT_CONFIDENCE_THRESHOLD", "DETECTION_TARGET_CONFIDENCE", "DETECTION_WORD_MARGIN"]


def test_the_setting_replaces_the_old_ones():
    assert not set(OLD_KEYS) & set(SETTINGS)
    setting = SETTINGS["DETECTION_SENSITIVITY"]
    assert (setting.default, setting.scope, setting.parse("-0.5")) == ("0", "guild", -0.5)


@pytest.mark.parametrize("old_key", OLD_KEYS)
def test_a_stored_old_key_is_dropped_on_load(data_dir, caplog, old_key):
    path = data_dir / "guild_config.json"
    path.write_text(json.dumps({"migrated_env": True, "guilds": {
        "111": {old_key: "0.6", "MIN_TEXT_LENGTH": "3"},
        "222": {old_key: "0.9"}}}), encoding="utf-8")
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        store = GuildConfigStore()
    assert store.overrides(111) == {"MIN_TEXT_LENGTH": "3"} and store.overrides(222) == {}
    dropped = [r for r in caplog.records if old_key in r.getMessage()]
    assert [r.levelno for r in dropped] == [logging.INFO]
    assert list(data_dir.glob("guild_config.json.*.bad")) == []
    assert store.save()
    assert old_key not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("old_key", OLD_KEYS)
def test_an_old_key_in_env_is_ignored(monkeypatch, old_key):
    monkeypatch.setenv(old_key, "not a number")
    assert config.load_config() == []
    assert cfg.DETECTION_SENSITIVITY == 0.0


async def test_config_sets_it_per_server(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("config set", interaction, key="DETECTION_SENSITIVITY", value="0.5")
    assert interaction.last.content == "✅ `DETECTION_SENSITIVITY` updated to `0.5`." + SERVER_NOTE
    assert flow_bot.settings_for(222).DETECTION_SENSITIVITY == 0.5
    assert flow_bot.settings_for(111).DETECTION_SENSITIVITY == 0.0
    refused = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("config set", refused, key="DETECTION_SENSITIVITY", value="4")
    assert refused.last.content == ("❌ Invalid value for `DETECTION_SENSITIVITY`: must be between -3.0 and 3.0\n"
                                    "-# Sensitivity, -3 to 3 (0 = normal): higher translates more, lower fewer.")
