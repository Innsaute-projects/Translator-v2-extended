"""Bug hunt TX: translatebot/config.py (settings parsers, .env handling). Findings are in tasks/findings/TX.md.

Tests without a marker pin correct behaviour. Marked tests show a confirmed bug (xfail strict).
"""
import math
import os

import pytest
from dotenv import dotenv_values

from translatebot import config
from translatebot.config import _force_emoji, _id_set, _number, _optional_id, cfg


def _admin_interaction(fake_discord):
    return fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])


# --- BH-TX-1: ${VAR} in a /config value is expanded when .env is loaded ---

async def test_config_value_is_not_expanded_from_other_env_variables(flow_bot, fake_discord, monkeypatch):
    typed = "${DISCORD_BOT_TOKEN} tone"
    # A bot-wide value is what goes to .env (task 28), and only the bot owner (100) sets one.
    ia = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    await fake_discord.command("config set", ia, key="TRANSLATION_NOTE_PERSONALITY", value=typed, scope="global")
    assert ia.last.text.startswith("✅")
    # load the file the way startup does (config._load_env_file), into a clean variable
    monkeypatch.setenv("TRANSLATION_NOTE_PERSONALITY", "")
    monkeypatch.delenv("TRANSLATION_NOTE_PERSONALITY")
    config._load_env_file()
    assert os.environ["TRANSLATION_NOTE_PERSONALITY"] == typed, "the next start would load the bot token as the personality"


def test_env_file_precondition_for_bh_tx_1():
    assert dotenv_values(config.ENV_FILE)["DISCORD_BOT_TOKEN"] == "test-token"


# --- BH-TX-2: nan / inf pass the number parser ---

@pytest.mark.parametrize("parser", [_number(float, positive=True), _number(float, 0)], ids=["positive", "min0"])
@pytest.mark.parametrize("raw", ["nan", "inf", "1e999"])
def test_number_refuses_non_finite_values(parser, raw):
    try:
        value = parser(raw)
    except ValueError:
        return
    assert math.isfinite(value), f"{raw!r} was accepted as {value}"


async def test_config_command_refuses_a_nan_batch_window(flow_bot, fake_discord):
    before = cfg.BATCH_WINDOW_SECONDS
    ia = _admin_interaction(fake_discord)
    await fake_discord.command("config set", ia, key="BATCH_WINDOW_SECONDS", value="nan")
    assert ia.last.text.startswith("❌"), ia.last.text
    assert cfg.BATCH_WINDOW_SECONDS == before


def test_bounded_number_refuses_nan():
    with pytest.raises(ValueError):
        _number(float, 0.0, 1.0)("nan")


# --- BH-TX-5: a malformed ID list crashes while config is imported ---

def test_id_set_with_a_bad_entry_does_not_raise(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})  # the bad entry is recorded here; keep it out of other tests
    monkeypatch.setenv("HUNT_IDS", "1,abc,3")
    assert _id_set("HUNT_IDS") >= {1, 3}


def test_id_set_valid():
    import os
    os.environ["HUNT_IDS_OK"] = "1, 2,,3"
    try:
        assert _id_set("HUNT_IDS_OK") == {1, 2, 3}
    finally:
        del os.environ["HUNT_IDS_OK"]


# --- BH-TX-17: FORCE_TRANSLATE_EMOJI accepts things that are not one emoji ---

@pytest.mark.finding("BH-TX-17")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-17")
def test_force_emoji_refuses_text_and_several_emoji():
    accepted = []
    for raw in ("!!", "日本語", "😀😀"):
        try:
            accepted.append(_force_emoji(raw))
        except ValueError:
            pass
    assert accepted == []


def test_force_emoji_accepts_unicode_and_custom_and_off():
    assert _force_emoji("🌐") == "🌐"
    assert _force_emoji("<:x:123>") == "<:x:123>"
    assert _force_emoji("off") == ""


# --- BH-TX-18: the numeric-ID parser lets Python's own message through ---

@pytest.mark.finding("BH-TX-18")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-18")
def test_optional_id_reason_is_the_friendly_one():
    with pytest.raises(ValueError) as info:
        _optional_id("²")
    assert str(info.value) == "must be a numeric ID"


def test_optional_id_basics():
    assert _optional_id("123") == 123
    assert _optional_id("off") is None and _optional_id("0") is None
    with pytest.raises(ValueError, match="must be a numeric ID"):
        _optional_id("abc")
