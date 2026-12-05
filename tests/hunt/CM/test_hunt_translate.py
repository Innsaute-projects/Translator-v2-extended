"""Bug hunt CM (task 13): /translate message|text|range and the link helpers (translatebot/commands/translate.py,
helpers.py). xfail-strict tests show findings in tasks/findings/CM.md; unmarked tests pin correct behaviour."""
import types

import discord
import pytest

from translatebot.config import RANGE_TRANSLATE_COOLDOWN

NO_ACCESS = "❌ Couldn't find that message, or you don't have access to it."
GERMAN = "Guten Morgen, wie geht es euch allen heute?"


def member_in(fake_discord, user_id, channel_id=3000, guild_id=111):
    channel = fake_discord.channels[channel_id]
    member = fake_discord.member_of(guild_id, user_id)
    return channel, member, fake_discord.interaction(member, channel)


def link(message):
    return message.jump_url


def private_thread(fake_discord):
    """Private thread 3101 under #general (3000) of Alpha; Ana (201) is its only member. One German message."""
    parent = fake_discord.channels[3000]
    thread = fake_discord.thread(parent, 3101, "secret", private=True, members=[201])
    message = fake_discord.message(thread, fake_discord.member_of(111, 201), GERMAN)
    return thread, message


# --- BH-CM-4: private-thread links ----------------------------------------------------------------------------------

@pytest.mark.finding("BH-CM-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-4")
async def test_a_private_thread_member_can_translate_a_message_linked_from_the_thread(flow_bot, fake_discord, fake_model):
    _, message = private_thread(fake_discord)
    fake_model.reply_json({"translation": "Good morning, how are you all today?", "source_language": "de"})
    fake_model.strict = False
    _, _, interaction = member_in(fake_discord, 201)  # Ana, a member of the thread, asks from #general
    await fake_discord.command("translate message", interaction, reraise=False, message=link(message))
    assert interaction.error is None, repr(interaction.error)
    assert interaction.last.embed is not None and "Good morning" in interaction.last.embed.description


@pytest.mark.finding("BH-CM-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-4")
async def test_a_non_member_gets_the_no_access_reply_for_a_private_thread_link(flow_bot, fake_discord, fake_model):
    _, message = private_thread(fake_discord)
    _, _, interaction = member_in(fake_discord, 206)  # Frieda is not in the thread
    await fake_discord.command("translate message", interaction, reraise=False, message=link(message))
    assert interaction.error is None, repr(interaction.error)
    assert interaction.last.content == NO_ACCESS


@pytest.mark.finding("BH-CM-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-4")
async def test_a_range_in_a_private_thread_does_not_crash(flow_bot, fake_discord, fake_model):
    _, message = private_thread(fake_discord)
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate range", interaction, reraise=False,
                               from_message=link(message), to_message=link(message))
    assert interaction.error is None, repr(interaction.error)


async def test_an_administrator_reads_a_private_thread_without_membership(flow_bot, fake_discord, fake_model):
    # correct today: Manage Threads (admins have it) skips the membership check
    _, message = private_thread(fake_discord)
    fake_model.reply_json({"translation": "Good morning, how are you all today?", "source_language": "de"})
    _, _, interaction = member_in(fake_discord, 205)
    await fake_discord.command("translate message", interaction, message=link(message))
    assert "Good morning" in interaction.last.embed.description


# --- links that must be refused (pinned: correct today) -------------------------------------------------------------

async def test_a_link_into_another_server_is_refused(flow_bot, fake_discord, fake_model):
    beta_message = fake_discord.message(fake_discord.channels[4000], fake_discord.member_of(222, 205), GERMAN)
    _, _, interaction = member_in(fake_discord, 205)  # 205 is in both servers; asks in Alpha
    await fake_discord.command("translate message", interaction, message=link(beta_message))
    assert interaction.last.content == NO_ACCESS
    assert fake_model.requests == []


async def test_a_link_into_a_channel_without_read_history_is_refused(flow_bot, fake_discord, fake_model):
    channel = fake_discord.channels[3002]
    channel.overrides[206] = discord.Permissions(view_channel=True, read_message_history=False)
    message = fake_discord.message(channel, fake_discord.member_of(111, 205), GERMAN)
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate message", interaction, message=link(message))
    assert interaction.last.content == NO_ACCESS
    assert fake_model.requests == []


# --- BH-CM-6: /translate range ignores to_message's channel -------------------------------------------------------

@pytest.mark.finding("BH-CM-6")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-6")
async def test_range_with_links_from_two_channels_is_refused(flow_bot, fake_discord, fake_model):
    fake_model.strict = False
    general, translate_on = fake_discord.channels[3000], fake_discord.channels[3001]
    mod = fake_discord.member_of(111, 205)
    start = fake_discord.message(general, mod, "Hallo zusammen, wie geht es euch?")
    fake_discord.message(general, mod, "Das ist eine zweite Nachricht hier.")
    end = fake_discord.message(translate_on, mod, "Und hier ist eine ganz andere Nachricht.")
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate range", interaction, from_message=link(start), to_message=link(end))
    # Today the range is read from #general only (the end link's channel is never looked at) and translated.
    assert fake_model.requests == []
    assert "channel" in (interaction.last.content or "")


# --- BH-CM-12: the range cooldown reply rounds the wait down -------------------------------------------------------

@pytest.mark.finding("BH-CM-12")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-12")
async def test_range_cooldown_never_says_wait_0s(flow_bot, fake_discord, fake_model, monkeypatch):
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr("translatebot.commands.translate.time", types.SimpleNamespace(monotonic=lambda: clock.now))
    flow_bot.range_cooldowns[206] = 1000.0 - RANGE_TRANSLATE_COOLDOWN + 0.4  # 0.4 s of cooldown left
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate range", interaction, from_message="1", to_message="2")
    assert interaction.last.content == "⏱️ Please wait 1s before using this command again."


# --- BH-CM-10: range translations are missing from /stats ----------------------------------------------------------

@pytest.mark.finding("BH-CM-10")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-CM-10")
async def test_range_translations_count_in_the_server_stats(flow_bot, fake_discord, fake_model):
    fake_model.translations("Hello everyone", "Second message", source="de")
    general = fake_discord.channels[3000]
    mod = fake_discord.member_of(111, 205)
    first = fake_discord.message(general, mod, "Hallo zusammen, wie geht es euch?")
    last = fake_discord.message(general, mod, "Das ist eine zweite Nachricht hier.")
    before = flow_bot.stats.get(111)["total"]
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate range", interaction, from_message=str(first.id), to_message=str(last.id))
    assert interaction.last.embed.author.name == "Range: 2 messages → en"
    assert flow_bot.stats.get(111)["total"] == before + 2  # /translate message and auto-translation both count


async def test_translate_message_counts_in_the_server_stats(flow_bot, fake_discord, fake_model):
    # the comparison point for BH-CM-10
    fake_model.reply_json({"translation": "Good morning", "source_language": "de"})
    message = fake_discord.message(fake_discord.channels[3000], fake_discord.member_of(111, 205), GERMAN)
    before = flow_bot.stats.get(111)["total"]
    _, _, interaction = member_in(fake_discord, 206)
    await fake_discord.command("translate message", interaction, message=str(message.id))
    assert flow_bot.stats.get(111)["total"] == before + 1
