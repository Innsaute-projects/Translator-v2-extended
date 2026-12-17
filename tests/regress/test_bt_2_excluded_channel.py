"""BH-BT-2 (decisions W4): a channel a mod excluded keeps its translations out of the shared translations channel."""
import json
from types import SimpleNamespace

import discord
import pytest

from translatebot.stores.guild import AutoTranslateStore

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."


@pytest.fixture
def dedicated(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")  # server keys (contract v2, 3.3)
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3002")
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
    assert ia.last.embed.to_dict()["fields"][2] == {
        "name": "Excluded from the translations channel (2)", "value": "<#3000>\n<#3003>", "inline": False}


async def test_list_omits_the_line_when_nothing_is_excluded(flow_bot, fake_discord):
    ia = fake_discord.interaction(fake_discord.member_of(222, 205), fake_discord.channels[4000])
    await fake_discord.command("autotranslate list", ia)
    assert "Excluded" not in [f["name"] for f in ia.last.embed.to_dict()["fields"]]


async def _thread_command(fake_discord, flow_bot, excluded, **kwargs):
    ia = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3100])
    await fake_discord.command("autotranslate exclude", ia, excluded=excluded, **kwargs)
    return ia.last.content


async def test_off_for_a_thread_of_an_excluded_channel_says_it_still_follows_the_parent(flow_bot, fake_discord):
    flow_bot.auto_translate.set_excluded(111, 3000, True)
    flow_bot.auto_translate.set_excluded(111, 3100, True)
    reply = await _thread_command(fake_discord, flow_bot, "off")
    assert reply.startswith(
        "ℹ️ <#3100> follows <#3000>, which is excluded from the translations channel, so its translations still post in the thread.")
    assert flow_bot.auto_translate.excluded_channels(111) == [3000, 3003]  # the thread's own entry is dropped
    assert flow_bot.auto_translate.is_excluded(111, 3100, 3000)


async def test_off_for_a_channel_that_is_not_excluded_changes_nothing(flow_bot, fake_discord, data_dir):
    before = (data_dir / "auto_translate.json").read_text(encoding="utf-8")
    ia = _ia(fake_discord, 3000)
    await fake_discord.command("autotranslate exclude", ia, excluded="off")
    assert ia.last.content.startswith("ℹ️ <#3000> isn't excluded from the translations channel.")
    assert (data_dir / "auto_translate.json").read_text(encoding="utf-8") == before


async def test_on_for_an_already_excluded_channel_changes_nothing_and_has_no_note(flow_bot, fake_discord, data_dir):
    flow_bot.auto_translate.set_excluded(111, 3000, True)
    before = (data_dir / "auto_translate.json").read_text(encoding="utf-8")
    ia = _ia(fake_discord, 3000)
    await fake_discord.command("autotranslate exclude", ia, excluded="on")
    assert ia.last.content == "ℹ️ <#3000> is already excluded from the translations channel."  # no note: nothing changed
    assert (data_dir / "auto_translate.json").read_text(encoding="utf-8") == before


async def test_on_for_a_thread_under_an_excluded_parent_records_its_own_exclusion(flow_bot, fake_discord):
    flow_bot.auto_translate.set_excluded(111, 3000, True)
    reply = await _thread_command(fake_discord, flow_bot, "on")
    assert reply.startswith("✅ <#3100> is now **excluded** from the translations channel")
    flow_bot.auto_translate.set_excluded(111, 3000, False)  # un-excluding the parent keeps the thread out
    assert flow_bot.auto_translate.is_excluded(111, 3100, 3000)
    assert (await _thread_command(fake_discord, flow_bot, "on")).startswith("ℹ️ <#3100> is already excluded")


async def test_a_private_thread_posts_in_itself_whatever_the_store_says(dedicated, fake_model):
    bot, fake_discord = dedicated
    fake_discord.thread(fake_discord.channels[3001], 3101, "secret", private=True)
    assert not bot.auto_translate.is_excluded(111, 3101, 3001)
    await _say(fake_discord, fake_model, 3101)
    assert _targets(fake_discord) == [3101]


async def test_exclude_off_for_a_private_thread_changes_nothing(flow_bot, fake_discord, data_dir):
    fake_discord.thread(fake_discord.channels[3001], 3101, "secret", private=True)
    before = (data_dir / "auto_translate.json").read_text(encoding="utf-8")
    ia = _ia(fake_discord, 3101)
    await fake_discord.command("autotranslate exclude", ia, excluded="off")
    assert ia.last.content.startswith("ℹ️ <#3101> is a private thread, so its translations always post in the thread.")
    assert (data_dir / "auto_translate.json").read_text(encoding="utf-8") == before


def test_a_channel_of_unknown_kind_or_a_thread_without_parent_counts_as_excluded(make_bot):
    bot = make_bot()
    # The gateway builds the channel of a message in an uncached channel like this: no type.
    untyped = discord.PartialMessageable(state=None, id=9, guild_id=111)
    assert untyped.type is None
    pending = SimpleNamespace(message=SimpleNamespace(guild=SimpleNamespace(id=111), channel=untyped))
    assert bot._excluded_from_dedicated(pending) is True
    pending.message.channel = discord.PartialMessageable(state=None, id=9, guild_id=111, type=discord.ChannelType.public_thread)
    assert bot._excluded_from_dedicated(pending) is True
    pending.message.channel = discord.PartialMessageable(state=None, id=9, guild_id=111, type=discord.ChannelType.text)
    assert bot._excluded_from_dedicated(pending) is False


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
