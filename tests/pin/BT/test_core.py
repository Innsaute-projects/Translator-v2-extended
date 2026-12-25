"""Pins for translatebot/bot/core.py (task 8): the TranslateBot flows as they behave now, odd results included."""
import asyncio
import copy
import json
import logging

import discord
import pytest

from fakes import forbidden
from translatebot.bot.batching import PendingMessage
from translatebot.cache import TranslationResult
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
ENGLISH = "Good morning, how are you all today? I hope you slept well."
CONTENT = "Guten Morgen zusammen"


@pytest.fixture
def world(flow_bot, fake_discord, fake_model):
    return flow_bot, fake_discord, fake_model


def _log_channel(fake_discord):
    channel = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    return channel


# --- on_message filters ---

@pytest.mark.parametrize("channel_id, user_id, text", [
    (3001, 203, GERMAN),        # muted forever
    (3002, 206, GERMAN),        # auto-translation off in this channel
    (4000, 206, GERMAN),        # guild 222: auto off
    (5000, 206, GERMAN),        # guild 333: not activated
    (3001, 206, "   "),         # blank
    (3001, 206, ENGLISH),       # already English
])
async def test_on_message_ignores(world, channel_id, user_id, text):
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[channel_id]
    await fake_discord.say(channel, fake_discord.member_of(channel.guild.id, user_id), text)
    await fake_discord.settle()
    assert channel.sent == [] and fake_model.requests == [] and bot._batches == {}


async def test_on_message_ignores_bots_and_ignored_users(world, set_constant):
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[3001]
    robot = fake_discord.member(fake_discord.guilds[111], fake_discord.user(777, "Robo", bot=True))
    await fake_discord.say(channel, robot, GERMAN)
    set_constant("IGNORED_USER_IDS", {206})
    await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()
    assert fake_model.requests == []


async def test_messages_in_one_window_go_in_one_call_in_creation_order(world):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.1
    fake_model.translations("one", "two", source="de")
    channel = fake_discord.channels[3001]
    before = copy.deepcopy(bot.stats.get(111))
    await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.say(channel, fake_discord.member_of(111, 205), GERMAN_2)
    await fake_discord.settle()
    [request] = fake_model.requests
    assert [m["text"] for m in request.items] == [GERMAN, GERMAN_2]
    assert [p.embed.description for p in channel.sent] == ["one", "two"]
    after = bot.stats.get(111)
    assert (after["api_calls"] - before["api_calls"], after["total"] - before["total"]) == (1, 2)
    assert after["by_language"]["de"] - before["by_language"].get("de", 0) == 2


async def test_max_batch_age_flushes_at_once(world, caplog):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS, cfg.MAX_BATCH_AGE_SECONDS = 30.0, 0.0001
    fake_model.translations(ENGLISH, ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)  # opens the batch
        await asyncio.sleep(0.01)
        await fake_discord.say(channel, fake_discord.member_of(111, 205), GERMAN_2)  # batch too old: flush now
        await fake_discord.until(lambda: len(channel.sent) == 2)
    assert "Batch in channel 3001 hit MAX_BATCH_AGE_SECONDS; flushing 2 message(s) now." in caplog.messages


async def test_messages_from_two_guilds_go_in_separate_calls(world):
    bot, fake_discord, fake_model = world
    fake_model.handler = lambda request: {"translations": [
        {"id": m["id"], "translation": "EN " + m["text"][:5], "source_language": "de"}
        for m in request.items]}
    a, b = fake_discord.channels[3001], fake_discord.channels[4001]
    await fake_discord.say(a, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.say(b, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.settle()
    sent = [(p.target.id, p.embed.description) for p in fake_discord.sent if p.kind == "message"]
    assert sorted(sent) == [(3001, "EN Guten"), (4001, "EN Ich h")]
    assert sorted(len(r.items) for r in fake_model.requests) == [1, 1]
    assert "Kirito" in fake_model.requests[0].system or "Kirito" in fake_model.requests[1].system


# --- take_packed (queue packing) ---

def _queued(fake_discord, guild_channel, text):
    from translatebot.api.parsing import TranslationItem
    channel = fake_discord.channels[guild_channel]
    message = fake_discord.message(channel, fake_discord.member_of(channel.guild.id, 206), text)
    return PendingMessage(message, "de"), TranslationItem(text)


def test_take_packed_takes_first_guild_within_budget(make_bot, fake_discord, set_constant):
    bot = make_bot()
    a1, b1, a2, a3 = (_queued(fake_discord, 3001, "a" * 10), _queued(fake_discord, 4001, "b"),
                      _queued(fake_discord, 3001, "c" * 10), _queued(fake_discord, 3000, "d"))
    bot._queue = [a1, b1, a2, a3]
    assert bot._take_packed() == [a1, a2, a3] and bot._queue == [b1]

    import translatebot.bot.core as core
    budget = a1[1].size + a3[1].size
    set_constant("batch_budget", lambda language, terms, personality, max_context: budget)
    assert core.batch_budget("en", None, "", 5) == budget
    bot._queue = [a1, b1, a2, a3]
    assert bot._take_packed() == [a1] and bot._queue == [b1, a2, a3]  # a2 doesn't fit: a3 waits behind it (BH-BT-17)
    big = _queued(fake_discord, 3001, "x" * 100)
    bot._queue = [big, a1]
    assert bot._take_packed() == [big] and bot._queue == [a1]  # the first item always goes, even over budget


# --- edits ---

async def test_edit_of_a_translated_message_posts_a_new_marked_translation(world):
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de").translations("Edited", source="de")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.until(lambda: len(channel.sent) == 2)
    first, second = channel.sent
    assert first.embed.author.name == "Frieda  (de → en)" and first.embed.footer.text is None
    assert second.embed.author.name == "✏️ Frieda  (de → en)"
    assert second.embed.footer.text == "This message was edited after being translated."
    assert second.embed.fields[0].value == GERMAN_2
    assert not first.message.deleted  # the old translation stays


async def test_edits_that_do_not_retranslate(world):
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[3001]
    untranslated = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.edit(untranslated, GERMAN_2)  # never translated: ignored
    fake_model.translations(ENGLISH, source="de")
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    await fake_discord.edit(message, ENGLISH + " Now it is English text only.")  # no foreign language
    await fake_discord.edit(message, ENGLISH + " Now it is English text only.")  # same content
    await fake_discord.settle()
    assert len(fake_model.requests) == 1 and len(channel.sent) == 1
    assert bot.cache.get(message, "en", bot.revision_for(111)) is None  # the edit still dropped the cached translation


async def test_message_edited_while_in_flight_is_requeued_once(world):
    bot, fake_discord, fake_model = world
    fake_model.translations("Old", source="de", delay=0.2).translations("New", source="de")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: fake_model.requests)
    message.content = GERMAN_2  # edited before the reply arrives (no edit event: it was not translated yet)
    await fake_discord.until(lambda: channel.sent)
    await fake_discord.settle()
    assert [r.items[0]["text"] for r in fake_model.requests] == [GERMAN, GERMAN_2]
    [post] = channel.sent
    assert post.embed.description == "New" and post.embed.author.name.startswith("✏️ ")


# --- deletes ---

async def test_delete_before_the_window_closes_sends_nothing(world):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.1
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.delete(message)
    await fake_discord.settle()
    assert fake_model.requests == [] and channel.sent == []
    assert message.id in bot._deleted


async def test_deleted_pending_menu_request_is_told(world):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.1
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.delete(message)
    await fake_discord.settle()
    assert interaction.last.content == "That message was deleted before it could be translated."
    assert interaction.last.ephemeral and fake_model.requests == []


async def test_delete_while_in_flight_tells_requester_and_posts_nothing(world):
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de", delay=0.2)
    channel = fake_discord.channels[3001]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.until(lambda: fake_model.requests)
    await fake_discord.delete(message)
    await fake_discord.settle()
    assert interaction.last.content == "That message was deleted before it could be translated."
    assert channel.sent == []


async def test_bulk_delete_leaves_every_post_up(world):
    """decisions.md W3-1: a posted translation is never deleted by the bot."""
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.05
    fake_model.translations("one", "two", source="de")
    channel = fake_discord.channels[3001]
    m1 = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    m2 = await fake_discord.say(channel, fake_discord.member_of(111, 205), GERMAN_2)
    await fake_discord.until(lambda: len(channel.sent) == 2)
    await fake_discord.delete(m1, m2)
    assert not any(p.message.deleted for p in channel.sent)
    assert m1.id in bot._deleted and m2.id in bot._deleted


# --- reactions ---

async def test_every_reaction_posts_and_only_a_new_revision_calls_again(world):
    """decisions.md W5-D11."""
    bot, fake_discord, fake_model = world
    fake_model.reply_json({"translation": ENGLISH, "source_language": "de"})
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    await fake_discord.react(message, fake_discord.member_of(111, 201))
    assert len(fake_model.requests) == 1 and [post.embed.description for post in channel.sent] == [ENGLISH] * 2
    assert channel.sent[-1].embed.footer.text == "Requested by Ana via 🌐 reaction"
    bot.bump_revision()
    fake_model.reply_json({"translation": "Again", "source_language": "de"})
    await fake_discord.react(message, fake_discord.member_of(111, 201))
    assert len(fake_model.requests) == 2 and channel.sent[-1].embed.footer.text == "Requested by Ana via 🌐 reaction"


async def test_reaction_after_auto_translation_posts_it_again_from_the_cache(world):
    """decisions.md W5-D11."""
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    hits = bot.stats.get(111)["cache_hits"]
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(fake_model.requests) == 1 and bot.stats.get(111)["cache_hits"] == hits + 1
    assert [post.embed.description for post in channel.sent] == [ENGLISH] * 2
    assert channel.sent[-1].embed.footer.text == "Requested by Mod via 🌐 reaction"


async def test_reaction_uses_cache_after_a_private_translation(world):
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.until(lambda: interaction.replies)
    hits = bot.stats.get(111)["cache_hits"]
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(fake_model.requests) == 1 and bot.stats.get(111)["cache_hits"] == hits + 1
    assert channel.sent[-1].embed.author.name == "🔦 Frieda  (de → en)"


async def test_a_private_translation_does_not_make_later_edits_public(world):
    """decisions.md W5-D11: in an auto-translated channel, a message nobody saw translated stays that way."""
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)  # never auto-translated
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.until(lambda: interaction.replies)
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.settle()
    assert len(fake_model.requests) == 1 and channel.sent == []


@pytest.mark.parametrize("case", ["wrong-emoji", "bot-reactor", "unactivated", "bot-author", "no-emoji-setting",
                                  "unknown-channel", "message-gone"])
async def test_reaction_ignored(world, case):
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[5000 if case == "unactivated" else 3002]
    guild_id = channel.guild.id
    author = fake_discord.member_of(guild_id, 206)
    if case == "bot-author":
        author = fake_discord.member(fake_discord.guilds[111], fake_discord.user(777, "Robo", bot=True))
    message = fake_discord.message(channel, author, GERMAN)
    reactor = fake_discord.member_of(guild_id, 205)
    if case == "bot-reactor":
        reactor = fake_discord.member(fake_discord.guilds[111], fake_discord.user(778, "Robo2", bot=True))
    if case == "no-emoji-setting":
        cfg.FORCE_TRANSLATE_EMOJI = ""
    if case == "unknown-channel":
        del fake_discord.channels[3002]
    if case == "message-gone":
        fake_discord.remove_message(message)
    await fake_discord.react(message, reactor, emoji="👍" if case == "wrong-emoji" else "🌐")
    assert fake_model.requests == [] and channel.sent == []
    assert message.id not in bot._reaction_inflight


async def test_reaction_failure_is_answered_and_can_be_retried(world, caplog):
    bot, fake_discord, fake_model = world
    fake_model.reply(status=500, times=2)
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert f"Reaction translation failed for message {message.id}" in caplog.messages
    assert message.id not in bot._reaction_noticed
    [warning] = channel.sent
    assert warning.content == "❌ Couldn't translate that right now. Please try again in a moment."
    assert warning.message.reference.message_id == message.id
    for key in bot.keys.keys:
        key.cooldown_until = 0.0
    bot.on_demand_cooldowns.clear()  # past the member's on-demand cooldown (D4)
    fake_model.reply("SKIP")
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert channel.sent[-1].content == "Nothing to translate: it's already in `en`, or has no words to translate."
    assert len(channel.sent) == 2 and bot._reaction_noticed[message.id] == (bot.revision_for(111), GERMAN)
    bot.on_demand_cooldowns.clear()
    await fake_discord.react(message, fake_discord.member_of(111, 201))
    assert len(channel.sent) == 2  # "nothing to translate" is said once; a repeat adds nothing


async def test_reaction_on_a_message_without_text_says_so(world):
    """A forward, an image or an embed has no text of its own (W5-D8)."""
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), "  ")
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    [reply] = channel.sent
    assert reply.content.startswith("Nothing to translate: I found no text")
    assert reply.message.reference.message_id == message.id and fake_model.requests == []


async def test_reaction_posts_a_translation_labelled_as_the_target(world):
    """A mixed message the model calls English still has its translation posted (W5-D8)."""
    bot, fake_discord, fake_model = world
    fake_model.reply_json({"translation": "bro this is not working, please check", "source_language": "en"})
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), "bro ye kaam nahi kar raha, pls check")
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    [post] = channel.sent
    assert post.embed.description == "bro this is not working, please check"


# --- translate_message ---

async def test_translate_message_caches_and_counts(world):
    bot, fake_discord, fake_model = world
    fake_model.reply_json({"translation": "Bonjour", "source_language": "de"})
    channel = fake_discord.channels[3002]
    fake_discord.message(channel, fake_discord.member_of(111, 205), "Hallo Frieda!")
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    before = dict(bot.stats.get(111))
    first = await bot.translate_message(message, "fr", bot.settings_for(111))
    second = await bot.translate_message(message, "fr", bot.settings_for(111))
    assert first.translation == second.translation == "Bonjour"
    # Task 37 (P5): the single request is a transcript; the earlier message is context before "id" 0.
    assert fake_model.requests[0].payload == {
        "server": channel.guild.name, "channel": channel.name,
        "transcript": [{"author": "Mod", "text": "Hallo Frieda!"}, {"id": 0, "author": "Frieda", "text": GERMAN}],
        "query": ""}
    after = bot.stats.get(111)
    assert (after["api_calls"] - before["api_calls"], after["cache_hits"] - before["cache_hits"]) == (1, 1)


async def test_translate_message_failure_is_not_cached_but_counted(world):
    bot, fake_discord, fake_model = world
    fake_model.reply(status=500, times=2)
    message = fake_discord.message(fake_discord.channels[3002], fake_discord.member_of(111, 206), GERMAN)
    calls = bot.stats.get(111)["api_calls"]
    assert (await bot.translate_message(message, "en", bot.settings_for(111))).failed
    assert bot.cache.get(message, "en", bot.revision_for(111)) is None
    assert bot.stats.get(111)["api_calls"] == calls + 1


# --- delivery outcomes ---

async def test_menu_request_failed_and_skipped_answers(world):
    bot, fake_discord, fake_model = world
    channel = fake_discord.channels[3002]
    fake_model.reply(status=500, times=2)
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    failed = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", failed, message)
    await fake_discord.until(lambda: failed.replies)
    assert failed.last.content == "❌ Couldn't translate that right now. Please try again in a moment."

    for key in bot.keys.keys:
        key.cooldown_until = 0.0  # both keys cool down 30 s after the 500s
    bot.on_demand_cooldowns.clear()  # past the member's on-demand cooldown (D4)
    fake_model.translations("SKIP", source="en")
    english = fake_discord.message(channel, fake_discord.member_of(111, 206), ENGLISH)
    skipped = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", skipped, english)
    await fake_discord.until(lambda: skipped.replies)
    assert skipped.last.content == "Nothing to translate: it's already in `en`, or has no words to translate."
    assert channel.sent == []


async def test_menu_request_and_auto_translation_merge(world):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.1
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.settle()
    assert len(fake_model.requests) == 1
    [post] = channel.sent
    assert post.embed.author.name == "Frieda  (de → en)"  # merged: not forced any more, so no 🔦
    assert interaction.last.embed.description == ENGLISH


async def test_send_forbidden_alerts_log_channel_and_is_not_remembered(world):
    bot, fake_discord, fake_model = world
    log = _log_channel(fake_discord)
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    channel.raise_on["send"] = forbidden()
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: log.sent)
    await fake_discord.settle()
    assert log.sent[0].embed.description == "⚠️ Missing permission to send messages in <#3001>."
    assert log.sent[0].embed.color == discord.Color.orange()
    assert message.id not in bot._translated


async def test_send_http_error_is_only_logged(world, caplog):
    bot, fake_discord, fake_model = world
    from fakes import http_error
    log = _log_channel(fake_discord)
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    channel.raise_on["send"] = http_error(500)
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
        await fake_discord.settle()
    assert log.sent == []
    assert any(m.startswith("Failed to send translation in 3001:") for m in caplog.messages)


async def test_dedicated_channel_mode(world):
    bot, fake_discord, fake_model = world
    bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")  # server keys: only guild 111 uses it
    bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3002")
    fake_model.handler = lambda request: {"translations": [
        {"id": m["id"], "translation": "EN", "source_language": "de"} for m in request.items]}
    await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()
    assert [p.target.id for p in fake_discord.sent if p.kind == "message"] == [3002]

    fake_model.handler = None
    fake_model.reply_json({"translation": "EN", "source_language": "de"})
    other = fake_discord.channels[4001]  # a different server keeps posting in its source channel
    message = fake_discord.message(other, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.react(message, fake_discord.member_of(222, 205))
    assert [p.target.id for p in fake_discord.sent if p.kind == "message"] == [3002, 4001]


async def test_dedicated_channel_missing_posts_in_the_source_channel_and_alerts(world, caplog):
    """A2 (contract v2; was CL-BT-1's "posts nothing"): the server's own channels take over until it's fixed."""
    bot, fake_discord, fake_model = world
    log = _log_channel(fake_discord)
    bot.guild_config.set(222, "OUTPUT_MODE", "dedicated_channel")
    bot.guild_config.set(222, "TRANSLATIONS_CHANNEL_ID", "123")
    fake_model.reply_json({"translation": ENGLISH, "source_language": "de"})
    channel = fake_discord.channels[4001]
    message = fake_discord.message(channel, fake_discord.member_of(222, 206), GERMAN)
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        await fake_discord.react(message, fake_discord.member_of(222, 205))
    assert [p.embed.description for p in channel.sent] == [ENGLISH]
    assert [s.embed.description for s in log.sent] == [
        "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's fixed."]
    assert "Dedicated translations channel 123 of guild 222 not found" in caplog.messages
    assert message.id in bot._translated


async def test_no_api_key_drops_the_queue(world, caplog):
    bot, fake_discord, fake_model = world
    for key in bot.keys.keys:
        key.disabled_reason = "HTTP 401"
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        await fake_discord.context_menu("Translate", interaction, message)
        await fake_discord.until(lambda: interaction.replies)
    assert "No API key available; dropping 1 queued message(s)." in caplog.messages
    assert interaction.last.content == "❌ Couldn't translate that right now. Please try again in a moment."
    assert bot._queue == []


async def test_translate_call_crash_fails_everyone(world, monkeypatch):
    bot, fake_discord, fake_model = world
    log = _log_channel(fake_discord)

    async def boom(*args, **kwargs):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(bot.api, "translate_batch", boom)
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.until(lambda: interaction.replies)
    await fake_discord.settle()
    assert interaction.last.content == "❌ Something went wrong while translating that. Please try again in a moment."
    assert log.sent[0].embed.description == "⚠️ A translation call failed: RuntimeError: kaputt"
    assert not any(k.busy for k in bot.keys.keys)  # the unused key was released
    assert all(k.calls == 0 for k in bot.keys.keys)


async def test_flush_crash_fails_everyone(world, monkeypatch):
    bot, fake_discord, fake_model = world
    log = _log_channel(fake_discord)

    async def boom(message, max_messages):
        raise RuntimeError("no history")
    import translatebot.bot.core as core
    monkeypatch.setattr(core, "gather_context", boom)
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.until(lambda: interaction.replies)
    assert log.sent[0].embed.description == "⚠️ Translation batch failed in <#3002>: RuntimeError: no history"
    assert interaction.last.content == "❌ Something went wrong while translating that. Please try again in a moment."


async def test_followup_failure_does_not_count_as_delivered(world):
    bot, fake_discord, fake_model = world
    from fakes import http_error
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    total = bot.stats.get(111)["total"]
    await fake_discord.context_menu("Translate", interaction, message)
    interaction.raise_on["followup.send"] = http_error(500)
    await fake_discord.settle()
    assert message.id not in bot._translated and bot.stats.get(111)["total"] == total


# --- log channel, lifecycle, guild events ---

async def test_notify_log_channel(world):
    bot, fake_discord, fake_model = world
    await bot.notify_log_channel("nobody hears this")  # LOG_CHANNEL_ID unset
    log = _log_channel(fake_discord)
    await bot.notify_log_channel("x" * 5000)
    assert len(log.sent[0].embed.description) == 4000
    log.raise_on["send"] = forbidden()
    await bot.notify_log_channel("swallowed")
    assert len(log.sent) == 1


async def test_guild_join_dms_the_owner_of_unactivated_guilds(world):
    bot, fake_discord, fake_model = world
    await bot.on_guild_join(fake_discord.guilds[333])
    await bot.on_guild_join(fake_discord.guilds[111])
    [dm] = fake_discord.users[205].dms
    assert dm.content == ("Hi! I just joined **Gamma**.\n\n"
                          "To activate translation, the bot owner must run `/password` in any channel of that server.")


async def test_guild_join_dm_failure_is_logged(world, caplog):
    bot, fake_discord, fake_model = world
    fake_discord.users[205].raise_on["send"] = forbidden()
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        await bot.on_guild_join(fake_discord.guilds[333])
    assert "Could not DM owner of guild 333" in caplog.messages


async def test_guild_remove_revokes(world, data_dir):
    bot, fake_discord, fake_model = world
    await bot.on_guild_remove(fake_discord.guilds[111])
    assert not bot.auth.is_authorized(111)
    assert 111 not in json.loads((data_dir / "authorized_servers.json").read_text())["authorized_guild_ids"]


def test_bump_revision(make_bot):
    bot = make_bot()
    bot.bump_revision()
    bot.bump_revision()
    assert bot.revision == 2
    bot.bump_revision(222)  # a server's change: only that server's part (contract v2, 3.4)
    assert bot.revision == 2 and bot.revision_for(222) == (2, 1) and bot.revision_for(111) == (2, 0)


async def test_sync_commands_only_when_changed(make_bot, data_dir, monkeypatch):
    bot = make_bot()
    synced = []

    async def sync():
        synced.append(1)
        return [object()] * 3
    monkeypatch.setattr(bot.tree, "sync", sync)
    await bot._sync_commands()
    fingerprint = json.loads((data_dir / "command_sync.json").read_text())["fingerprint"]
    assert fingerprint == bot._command_fingerprint() and len(fingerprint) == 64
    await bot._sync_commands()
    assert synced == [1]


async def test_sync_failure_keeps_old_fingerprint(make_bot, data_dir, monkeypatch):
    bot = make_bot()

    async def sync():
        raise RuntimeError("offline")
    monkeypatch.setattr(bot.tree, "sync", sync)
    await bot._sync_commands()
    assert json.loads((data_dir / "command_sync.json").read_text())["fingerprint"] == ""


def test_env_api_key_import(data_dir, monkeypatch, caplog):
    (data_dir / "api_keys.json").unlink()
    monkeypatch.setenv("TRANSLATION_API_URL", " https://x.example/v1/ ")
    monkeypatch.setenv("TRANSLATION_API_KEY", " sk ")
    monkeypatch.delenv("TRANSLATION_MODEL", raising=False)
    from translatebot.bot.core import TranslateBot
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        bot = TranslateBot()
    [key] = bot.keys.keys
    assert (key.name, key.url, key.api_key, key.model) == ("key1", "https://x.example/v1/chat/completions", "sk", "glm-5.2:free")
    assert "Imported the API key from .env as key1." in caplog.messages
    assert json.loads((data_dir / "api_keys.json").read_text())["keys"][0]["name"] == "key1"


def test_no_keys_warns(data_dir, caplog, monkeypatch):
    (data_dir / "api_keys.json").unlink()
    monkeypatch.delenv("TRANSLATION_API_URL", raising=False)
    from translatebot.bot.core import TranslateBot
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        bot = TranslateBot()
    assert bot.keys.keys == [] and "No API keys configured. Add one with /apikey add." in caplog.messages


async def test_close_saves_dirty_stats(make_bot, data_dir):
    bot = make_bot()
    bot.stats.record_api_call(111)
    await bot.close()
    assert json.loads((data_dir / "stats.json").read_text())["111"]["api_calls"] == bot.stats.get(111)["api_calls"]


async def test_on_ready_logs(world, caplog):
    """The output mode is per server now (contract v2, 3.3), so the startup line no longer shows one."""
    bot, fake_discord, fake_model = world
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        await bot.on_ready()
    assert any(m.startswith("Target language: en | batch window: 0.01s | force emoji: 🌐 | API keys:") for m in caplog.messages)


async def test_failed_result_for_auto_translation_posts_nothing(world, caplog):
    bot, fake_discord, fake_model = world
    fake_model.reply(status=500, times=2)
    channel = fake_discord.channels[3001]
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
        await fake_discord.settle()
    assert channel.sent == []
    assert f"Translation failed for message {message.id}; not posting it." in caplog.messages


async def test_post_translations_direct(make_bot, fake_discord):
    """_post_translations with a hand-made failed and skipped result (no model involved)."""
    bot = make_bot()
    fake_discord.attach(bot)
    from translatebot.api.parsing import TranslationItem
    channel = fake_discord.channels[3001]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    pending = PendingMessage(message, "de")
    await bot._post_translations([(pending, TranslationItem(GERMAN))], [TranslationResult(GERMAN, skipped=True)])
    assert channel.sent == [] and message.id not in bot._translated
    await bot._post_translations([(pending, TranslationItem(GERMAN))], [TranslationResult("Hi", source_language="de")])
    assert channel.sent[0].embed.description == "Hi" and message.id in bot._translated
