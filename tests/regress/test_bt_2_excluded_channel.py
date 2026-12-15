"""BH-BT-2 (decisions W4): a channel a mod excluded keeps its translations out of the shared translations channel."""
import json

import pytest

from translatebot.config import cfg
from translatebot.stores.guild import AutoTranslateStore

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."


@pytest.fixture
def dedicated(flow_bot, fake_discord, fake_model):
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3002
    return flow_bot, fake_discord


def _targets(fake_discord):
    return [p.target.id for p in fake_discord.sent if p.kind == "message"]


async def _say(fake_discord, fake_model, channel_id):
    fake_model.translations("Good morning", source="de")
    await fake_discord.say(fake_discord.channels[channel_id], fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()


async def test_an_excluded_channel_posts_in_itself(dedicated, fake_model):
    bot, fake_discord = dedicated
    bot.auto_translate.set_excluded(111, 3001, True)
    await _say(fake_discord, fake_model, 3001)
    assert _targets(fake_discord) == [3001]


async def test_a_thread_of_an_excluded_channel_posts_in_itself(dedicated, fake_model):
    bot, fake_discord = dedicated
    bot.auto_translate.set_excluded(111, 3000, True)
    await _say(fake_discord, fake_model, 3100)
    assert _targets(fake_discord) == [3100]


async def test_a_channel_that_is_not_excluded_still_uses_the_translations_channel(dedicated, fake_model):
    bot, fake_discord = dedicated
    bot.auto_translate.set_excluded(111, 3000, True)
    await _say(fake_discord, fake_model, 3001)
    assert _targets(fake_discord) == [3002]


async def test_a_reaction_in_an_excluded_channel_posts_in_itself(dedicated, fake_model):
    bot, fake_discord = dedicated
    fake_model.reply_json({"translation": "EN", "source_language": "de"})
    bot.auto_translate.set_excluded(111, 3000, True)
    message = fake_discord.message(fake_discord.channels[3000], fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    await fake_discord.settle()
    assert _targets(fake_discord) == [3000]


async def test_exclusion_changes_nothing_outside_dedicated_mode(flow_bot, fake_discord, fake_model):
    flow_bot.auto_translate.set_excluded(111, 3001, True)
    await _say(fake_discord, fake_model, 3001)
    assert _targets(fake_discord) == [3001]


# --- /autotranslate exclude ---

def _ia(fake_discord, channel_id=3001):
    return fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[channel_id])


async def test_exclude_on_then_off(dedicated, data_dir):
    bot, fake_discord = dedicated
    ia = _ia(fake_discord)
    await fake_discord.command("autotranslate exclude", ia, excluded="on")
    assert (ia.last.content, ia.last.ephemeral) == (
        "✅ <#3001> is now **excluded** from the translations channel: its translations post in the channel itself.", True)
    assert bot.auto_translate.is_excluded(111, 3001)
    assert json.loads((data_dir / "auto_translate.json").read_text())["111"]["excluded"] == [3001, 3003]
    off = _ia(fake_discord)
    await fake_discord.command("autotranslate exclude", off, excluded="off", channel=fake_discord.channels[3001])
    assert off.last.content == "✅ <#3001> is **no longer excluded** from the translations channel."
    assert not bot.auto_translate.is_excluded(111, 3001)


async def test_exclude_says_when_no_translations_channel_is_in_use(flow_bot, fake_discord):
    ia = _ia(fake_discord, 3000)
    await fake_discord.command("autotranslate exclude", ia, excluded="on")
    assert ia.last.content == (
        "✅ <#3000> is now **excluded** from the translations channel: its translations post in the channel itself.\n"
        "-# No translations channel is in use right now, so this takes effect once one is set.")


async def test_exclude_is_mod_only(flow_bot, fake_discord):
    ia = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3001])
    await fake_discord.command("autotranslate exclude", ia, excluded="on")
    assert ia.last.content == "Only the server owner or an administrator can change auto-translate settings."
    assert not flow_bot.auto_translate.is_excluded(111, 3001)


async def test_list_shows_the_excluded_channels_on_one_line(flow_bot, fake_discord):
    flow_bot.auto_translate.set_excluded(111, 3000, True)
    ia = _ia(fake_discord)
    await fake_discord.command("autotranslate list", ia)
    assert ia.last.embed.to_dict()["fields"][-1] == {
        "name": "Excluded from the translations channel", "value": "<#3000>, <#3003>", "inline": False}


async def test_list_omits_the_line_when_nothing_is_excluded(flow_bot, fake_discord):
    ia = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("autotranslate list", ia)
    assert "Excluded" not in [f["name"] for f in ia.last.embed.to_dict()["fields"]]


# --- the store ---

def test_an_old_file_without_excluded_loads_empty(data_dir):
    (data_dir / "auto_translate.json").write_text('{"111": {"enabled": false, "channels": {"1": true}}}', encoding="utf-8")
    store = AutoTranslateStore()
    assert store.excluded_channels(111) == [] and not store.is_excluded(111, 1)


def test_one_bad_excluded_id_is_dropped_alone(data_dir):
    (data_dir / "auto_translate.json").write_text(
        '{"111": {"enabled": false, "channels": {"1": true}, "excluded": [7, "x", 5, true, "9"]}}', encoding="utf-8")
    store = AutoTranslateStore()
    assert store.excluded_channels(111) == [5, 7, 9]
    assert store.guilds[111]["enabled"] is False and store.guilds[111]["channels"] == {1: True}


def test_is_excluded_follows_the_parent_channel(data_dir):
    store = AutoTranslateStore()
    assert store.is_excluded(111, 3003) and store.is_excluded(111, 9, 3003)
    assert not store.is_excluded(111, 9, 3001) and not store.is_excluded(222, 3003) and not store.is_excluded(333, 1)
