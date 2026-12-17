"""Bug hunt BT (task 12): translatebot/bot/core.py and bot/embeds.py. Each xfail test shows one finding in
tasks/findings/BT.md; a fix turns it into XPASS, which fails `check` until the markers are removed."""
import asyncio
import logging

import aiohttp
import pytest

from fakes import forbidden
from fakes.model import echo_translator
from translatebot.api.parsing import TranslationItem, batch_budget
from translatebot.bot.batching import PendingMessage
from translatebot.cache import TranslationResult
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."
ENGLISH = "Good morning, how are you all today? I hope you slept well."


@pytest.fixture
def world(flow_bot, fake_discord, fake_model):
    return flow_bot, fake_discord, fake_model


# --- BH-BT-4: a missing dedicated channel silences every server ---

@pytest.mark.finding("BH-BT-4")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-4")
async def test_missing_dedicated_channel_still_posts_in_the_source_channel(world):
    bot, fake_discord, fake_model = world
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 123  # unknown channel
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[4001]  # guild 222
    await fake_discord.say(channel, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.settle()
    assert len(fake_model.requests) == 1
    assert [post.embed.description for post in channel.sent] == [ENGLISH]


# --- BH-BT-5: an embed over Discord's 6000-character total is never posted ---

@pytest.mark.finding("BH-BT-5")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-5")
async def test_long_translation_with_a_note_is_still_posted(world):
    bot, fake_discord, fake_model = world
    fake_model.reply_json({"translations": [
        {"id": 0, "translation": "t" * 4100, "source_language": "de", "note": "n" * 1100}]})
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 206), " ".join([GERMAN] * 15))
    await fake_discord.settle()
    assert len(fake_model.requests) == 1
    assert len(channel.sent) == 1


# --- BH-BT-6: an older queued edit is translated and posted after a newer edit ---

@pytest.mark.finding("BH-BT-6")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-6")
async def test_superseded_edit_is_not_posted(world):
    bot, fake_discord, fake_model = world
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    for key in bot.keys.keys:  # every key busy: edits wait in the queue
        key.busy = True
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.until(lambda: len(bot._queue) == 1)
    await fake_discord.edit(message, GERMAN_3)
    await fake_discord.until(lambda: any(item.text == GERMAN_3 for _, item in bot._queue))
    for key in bot.keys.keys:
        await bot.api.release(key, used=False)
    await fake_discord.settle()
    assert [post.embed.description for post in channel.sent[1:]] == ["EN: " + GERMAN_3]


# --- BH-BT-7: api_calls counts a "call" that never reached the API ---

@pytest.mark.finding("BH-BT-7")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-7")
async def test_api_calls_not_counted_without_a_request(world):
    bot, fake_discord, fake_model = world
    for key in bot.keys.keys:
        key.disabled_reason = "HTTP 401"
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    calls = bot.stats.get(111)["api_calls"]
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert fake_model.requests == []
    assert bot.stats.get(111)["api_calls"] == calls


# --- BH-BT-8: one global revision: a change in one server re-opens reactions in every server ---

@pytest.mark.finding("BH-BT-8")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-8")
async def test_glossary_change_in_one_server_does_not_reopen_reactions_in_another(world):
    bot, fake_discord, fake_model = world
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3002]  # guild 111
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(channel.sent) == 1
    beta = fake_discord.channels[4000]  # guild 222 edits its own glossary
    await fake_discord.command("glossary add", fake_discord.interaction(fake_discord.member_of(222, 205), beta),
                               term="Kirito")
    await fake_discord.react(message, fake_discord.member_of(111, 201))
    assert len(fake_model.requests) == 1
    assert len(channel.sent) == 1


# --- BH-BT-10: a failure in _flush tells requesters already handed to the queue that theirs failed ---

@pytest.mark.finding("BH-BT-10")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-10")
async def test_flush_failure_does_not_fail_requests_already_queued(world):
    bot, fake_discord, fake_model = world
    cfg.BATCH_WINDOW_SECONDS = 0.3  # both requests in one batch
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3002]
    cached = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN_2)
    bot.cache.put(cached.id, cached.content, cfg.TARGET_LANGUAGE, TranslationResult("Cached", "de"), bot.revision_for(111))
    asked = fake_discord.message(channel, fake_discord.member_of(111, 205), GERMAN)
    channel.raise_on["send"] = aiohttp.ServerDisconnectedError()  # the cached post fails (not an HTTPException)
    await bot._enqueue(PendingMessage(cached, "de"))  # a public request served from the cache
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", interaction, asked)
    await fake_discord.until(lambda: any(r.embed for r in interaction.replies))
    await fake_discord.settle()
    assert interaction.last.embed.description == ENGLISH  # the queued request was answered ...
    assert [r.content for r in interaction.replies if r.content] == []  # ... so it must not also be told it failed


# --- BH-BT-11: a reaction whose post failed counts as done ---

@pytest.mark.finding("BH-BT-11")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-11")
async def test_reaction_whose_post_failed_can_be_retried(world):
    bot, fake_discord, fake_model = world
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    channel.raise_on["send"] = forbidden()
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert channel.sent == []
    del channel.raise_on["send"]  # a moderator fixes the permission; someone reacts again
    await fake_discord.react(message, fake_discord.member_of(111, 201))
    assert len(channel.sent) == 1


# --- BH-BT-12: reacting to an auto-translated message posts the same translation again ---

@pytest.mark.finding("BH-BT-12")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-12")
async def test_reaction_on_an_auto_translated_message_does_not_repost(world):
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(channel.sent) == 1


# --- BH-BT-13: reactions translate messages of IGNORED_USER_IDS ---

@pytest.mark.finding("BH-BT-13")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-13")
async def test_reaction_skips_ignored_users(world, set_constant):
    bot, fake_discord, fake_model = world
    fake_model.handler = echo_translator("EN: ")
    set_constant("IGNORED_USER_IDS", {206})
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert fake_model.requests == [] and channel.sent == []


# --- BH-BT-14: a message deleted while its translation is being sent keeps the translation ---

@pytest.mark.finding("BH-BT-14")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-14")
async def test_delete_during_the_send_still_removes_the_post(world, monkeypatch):
    bot, fake_discord, fake_model = world
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3001]
    sending, gate = asyncio.Event(), asyncio.Event()
    real_send = channel.send

    async def slow_send(*args, **kwargs):
        sending.set()
        await gate.wait()
        return await real_send(*args, **kwargs)
    monkeypatch.setattr(channel, "send", slow_send)
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(sending.is_set)
    await fake_discord.delete(message)
    gate.set()
    await fake_discord.until(lambda: channel.sent)
    await fake_discord.settle()
    assert [post.message.deleted for post in channel.sent] == [True]


# --- BH-BT-17: a later, smaller item overtakes one that did not fit ---

@pytest.mark.finding("BH-BT-17")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-17")
def test_take_packed_keeps_the_order_of_one_server(make_bot, fake_discord):
    bot = make_bot()
    channel = fake_discord.channels[3001]
    budget = batch_budget(cfg.TARGET_LANGUAGE, bot.glossary.terms(111), cfg.TRANSLATION_NOTE_PERSONALITY)

    def queued(text):
        message = fake_discord.message(channel, fake_discord.member_of(111, 206), text)
        return PendingMessage(message, "de"), TranslationItem(text)
    first, big, small = queued("a" * 10), queued("b" * budget), queued("c" * 10)
    bot._queue = [first, big, small]
    taken = bot._take_packed()
    assert taken == [first] and bot._queue == [big, small]


# --- BH-BT-19: re-queueing an edited in-flight message skips the checks an edit event makes ---

@pytest.mark.finding("BH-BT-19")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-BT-19")
async def test_in_flight_message_edited_to_english_is_not_sent_again(world):
    bot, fake_discord, fake_model = world
    fake_model.translations("Old", source="de", delay=0.2)
    fake_model.handler = echo_translator("", source="en")  # the model would answer "already English"
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: fake_model.requests)
    message.content = ENGLISH  # edited before the reply arrives (no edit event: not translated yet)
    await asyncio.sleep(0.3)
    await fake_discord.settle()
    assert channel.sent == []
    assert len(fake_model.requests) == 1


# --- pins: correct behaviour next to the findings ---

async def test_dedicated_channel_of_another_server_leaves_this_server_in_its_source_channel(world):
    bot, fake_discord, fake_model = world
    dedicated = fake_discord.text_channel(fake_discord.guilds[111], 3950, "translations")
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3950
    fake_model.handler = echo_translator("EN: ")
    beta = fake_discord.channels[4001]
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.settle()
    assert [p.embed.description for p in beta.sent] == ["EN: " + GERMAN] and dedicated.sent == []


async def test_embed_just_under_the_total_limit_is_posted(world):
    bot, fake_discord, fake_model = world
    fake_model.reply_json({"translations": [{"id": 0, "translation": "t" * 4000, "source_language": "de"}]})
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 206), " ".join([GERMAN] * 15))
    await fake_discord.settle()
    [post] = channel.sent
    assert len(post.embed.description) == 4000 and len(post.embed.fields[0].value) == 1024


async def test_reaction_with_failed_translation_can_be_retried(world, caplog):
    bot, fake_discord, fake_model = world
    fake_model.reply(status=500, times=2)
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert message.id not in bot._reaction_translated and message.id not in bot._reaction_inflight
