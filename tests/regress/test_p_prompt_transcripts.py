"""Task 37, prompt redesign (decisions.md P1, P3, P4, P5, P6): what the model receives.

P1 the target language as name and code; P3 names as "server name/username"; P4 the "ong" example; P5 per-channel
transcripts (shared context once, gap markers, reply_to, thread names, ranges, typed text); P6 nothing trimmed.
"""
import asyncio
import logging

from fakes.model import echo_translator
from translatebot import context
from translatebot.cache import TranslationResult
from translatebot.api.parsing import TranslationItem, batch_payload, gap_line
from translatebot.config import cfg, language_name
from translatebot.context import ContextMessage, earlier_limit
from translatebot.prompts import BATCH_PROMPT, SINGLE_PROMPT, render_prompt

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."


def frieda(fd):
    return fd.member_of(111, 206)


def mod(fd):
    return fd.member_of(111, 205)


def earlier(fd, channel, *texts):
    """Messages already in the channel's history (the bot is not told about them)."""
    return [fd.message(channel, mod(fd), text) for text in texts]


def ctx(text):
    return {"author": "Mod", "text": text}


def hold_keys(bot):
    """Make the dispatcher wait for a key until the returned event is set (so work piles up in the queue)."""
    gate, real = asyncio.Event(), bot.api.acquire

    async def held():
        await gate.wait()
        return await real()
    bot.api.acquire = held
    return gate


# --- P1, P4: the prompt text ---

def test_language_name_is_name_and_code_for_a_code_only():
    assert language_name("en") == "English (en)"
    assert language_name("PT") == "Portuguese (pt)"
    assert language_name("zh-cn") == "Simplified Chinese (zh-cn)"
    assert language_name("ZH_TW") == "Traditional Chinese (zh-tw)"
    assert language_name("nb") == "Norwegian Bokmal (nb)"
    assert language_name("zh") == language_name("ZH") == "Chinese (zh)"  # a base code TARGET_LANGUAGE accepts, as given
    # anything but a code goes to the prompt as typed: its detail (region, script, variety) is the user's (verify 1)
    for typed in ("pt-BR", "Brazilian Portuguese", "cantonese", "en-GB", "spanish", "klingon"):
        assert language_name(typed) == typed


async def test_a_typed_language_reaches_the_prompt_as_typed(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Obrigado", "source_language": "de"}, times=2)
    channel = fake_discord.channels[3000]
    for language in ("pt-BR", "cantonese"):
        interaction = fake_discord.interaction(frieda(fake_discord), channel)
        flow_bot.on_demand_cooldowns.clear()
        await fake_discord.command("translate text", interaction, text="Danke", language=language)
    assert "into pt-br at a user's" in fake_model.requests[0].system  # the option is lower-cased, nothing else
    assert "into cantonese at a user's" in fake_model.requests[1].system


def test_a_server_target_of_zh_is_named_chinese():
    assert "transcript into Chinese (zh)." in render_prompt(BATCH_PROMPT, "zh", None, "", 5)


def test_rendered_prompts_name_the_language_and_the_context_setting():
    batch = render_prompt(BATCH_PROMPT, "en", None, "", 5)
    assert batch.startswith("You are a translation engine for a Discord chat. Translate the marked messages of a "
                            "chat transcript into English (en).")
    assert 'Each message with an "id" comes with up to 5 earlier messages from its channel (a server setting)' in batch
    assert '(e.g. "lol", "bruh", "ong")' in batch and '"fr")' in batch  # "fr" stays only as the language-code example
    assert 'Names are written "server name/username"' in batch
    single = render_prompt(SINGLE_PROMPT, "ja", None, "", 3)
    assert "into Japanese (ja) at a user's one-off request" in single
    assert "It comes with up to 3 earlier messages from its channel (a server setting)." in single


def test_zero_context_wording():
    batch = render_prompt(BATCH_PROMPT, "en", None, "", 0)
    assert ('Messages with an "id" come without earlier messages (a server setting), so other messages of the channel '
            "may lie between them.") in batch
    assert "up to 0" not in batch and "{context_limit}" not in batch
    single = render_prompt(SINGLE_PROMPT, "en", None, "", 0)
    assert "It comes without earlier messages (a server setting)." in single and "up to 0" not in single


# --- P3: names ---

async def test_names_are_server_name_slash_username(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    nicked = fake_discord.member(fake_discord.guilds[111], fake_discord.users[206], nick="Half_Redacted")
    earlier(fake_discord, channel, "hello")
    await fake_discord.say(channel, nicked, GERMAN)
    await fake_discord.settle()
    [transcript] = fake_model.requests[0].transcripts
    assert transcript[-2:] == [ctx("hello"), {"id": 0, "author": "Half_Redacted/Frieda", "text": GERMAN}]
    assert [post.embed.description for post in channel.sent] == ["EN: " + GERMAN]


def test_ask_channel_history_lines_use_the_same_names(fake_discord):
    channel = fake_discord.channels[3000]
    nicked = fake_discord.member(fake_discord.guilds[111], fake_discord.users[206], nick="Half_Redacted")
    lines = context.format_context([fake_discord.message(channel, nicked, "hi"), fake_discord.message(channel, mod(fake_discord), "yo")])
    assert lines == "Half_Redacted/Frieda: hi\nMod: yo"


# --- P5: batch transcripts ---

async def test_shared_context_is_sent_once(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "2")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    earlier(fake_discord, channel, "one", "two")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.settle()
    [request] = fake_model.requests
    assert request.payload == {"server": "Alpha", "channels": [{"name": "translate-on", "transcript": [
        ctx("one"), ctx("two"), {"id": 0, "author": "Frieda", "text": GERMAN},
        {"id": 1, "author": "Frieda", "text": GERMAN_2}]}]}  # GERMAN is GERMAN_2's context too: once, as "id" 0
    assert [post.embed.description for post in channel.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_2]


async def test_a_counted_gap_line_sits_where_messages_are_left_out(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "2")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    earlier(fake_discord, channel, "a1", "a2", "a3")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    earlier(fake_discord, channel, "b1", "b2", "b3")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.settle()
    [transcript] = fake_model.requests[0].transcripts
    assert transcript == [ctx("a2"), ctx("a3"), {"id": 0, "author": "Frieda", "text": GERMAN}, "... 1 more message ...",
                          ctx("b2"), ctx("b3"), {"id": 1, "author": "Frieda", "text": GERMAN_2}]
    assert "up to 2 earlier messages" in fake_model.requests[0].system


async def test_with_no_context_there_are_no_gap_markers(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "0")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    earlier(fake_discord, channel, "in between")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.settle()
    [request] = fake_model.requests
    assert request.transcripts == [[{"id": 0, "author": "Frieda", "text": GERMAN},
                                    {"id": 1, "author": "Frieda", "text": GERMAN_2}]]
    assert 'Messages with an "id" come without earlier messages (a server setting)' in request.system


async def test_a_reply_quotes_only_the_message_it_replies_to(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "1")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    [pizza] = earlier(fake_discord, channel, "Who wants pizza\ntonight?")
    gone = earlier(fake_discord, channel, "deleted later")[0]
    earlier(fake_discord, channel, "x1", "x2")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN, reply_to=pizza)
    fake_discord.remove_message(gone)
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2, reply_to=gone)
    await fake_discord.settle()
    [transcript] = fake_model.requests[0].transcripts
    assert transcript == [ctx("x2"), {"id": 0, "author": "Frieda", "text": GERMAN, "reply_to": "Mod: Who wants pizza\ntonight?"},
                          {"id": 1, "author": "Frieda", "text": GERMAN_2}]  # an unreadable target: no "reply_to"


async def test_one_call_has_one_transcript_per_channel_and_a_thread_is_named_after_its_parent(flow_bot, fake_discord,
                                                                                            fake_model):
    fake_model.handler = echo_translator("EN: ")
    gate = hold_keys(flow_bot)
    on, thread = fake_discord.channels[3001], fake_discord.channels[3100]
    await fake_discord.say(on, frieda(fake_discord), GERMAN)
    await fake_discord.say(thread, frieda(fake_discord), GERMAN_2)
    await fake_discord.say(on, frieda(fake_discord), GERMAN_3)
    await fake_discord.until(lambda: len(flow_bot._queue) == 3)
    gate.set()
    await fake_discord.settle()
    [request] = fake_model.requests
    channels = {channel["name"]: [e["text"] for e in channel["transcript"] if "id" in e]
                for channel in request.payload["channels"]}
    assert channels == {"translate-on": [GERMAN, GERMAN_3], "general › alpha-thread": [GERMAN_2]}
    assert [item["id"] for item in request.items] == [0, 1, 2]  # ids count up in transcript order
    assert [p.embed.description for p in on.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_3]
    assert [p.embed.description for p in thread.sent] == ["EN: " + GERMAN_2]


async def test_the_same_message_twice_in_one_pack_gets_a_result_for_each(flow_bot, fake_discord, fake_model):
    """Verify 2: two queued items of one message each get their own "id" row; neither comes back failed."""
    from translatebot.bot.core import translation_item
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    earlier(fake_discord, channel, "before")
    message = fake_discord.message(channel, frieda(fake_discord), GERMAN)
    item = await translation_item(message, 5)
    key = await flow_bot.api.acquire()
    results = await flow_bot.api.translate_batch([item, item], "en", None, key=key, personality="", max_context=5)
    assert [(r.translation, r.failed) for r in results] == [("EN: " + GERMAN, False), ("EN: " + GERMAN, False)]
    [transcript] = fake_model.requests[0].transcripts
    assert transcript == [ctx("before"), {"id": 0, "author": "Frieda", "text": GERMAN},
                          {"id": 1, "author": "Frieda", "text": GERMAN}]  # no gap marker between the copies


# --- P7: ignored users are context; P8: counted gap lines ---

def test_both_prompts_say_ignored_messages_are_context_only():
    line = 'A message marked "ignored": true is from someone the bot never translates: use it as context only.'
    for template in (BATCH_PROMPT, SINGLE_PROMPT):
        names = next(l for l in template.split("\n") if l.startswith("Names are written"))
        assert template.split("\n")[template.split("\n").index(names) + 1] == line
    assert '"... 2 more messages ..."]}]}' in BATCH_PROMPT  # the Input example
    assert 'a line like "... 3 more messages ..." marks where messages were left out' in render_prompt(
        BATCH_PROMPT, "en", None, "", 5)
    assert "skipped\": true" not in BATCH_PROMPT and "{\"skipped\"" not in BATCH_PROMPT


async def test_an_ignored_users_message_is_context_marked_ignored(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("IGNORED_USER_IDS", {205})
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    earlier(fake_discord, channel, "ignore me")
    await fake_discord.say(channel, mod(fake_discord), GERMAN_3)  # never translated (D3)
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    await fake_discord.settle()
    [request] = fake_model.requests
    assert request.transcripts == [[{"author": "Mod", "text": "ignore me", "ignored": True},
                                    {"author": "Mod", "text": GERMAN_3, "ignored": True},
                                    {"id": 0, "author": "Frieda", "text": GERMAN}]]
    assert [p.embed.description for p in channel.sent] == ["EN: " + GERMAN]


async def test_a_range_keeps_ignored_messages_as_context(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("IGNORED_USER_IDS", {205})
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "1")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3000]
    earlier(fake_discord, channel, "before")
    first = fake_discord.message(channel, mod(fake_discord), GERMAN_3)
    last = fake_discord.message(channel, frieda(fake_discord), GERMAN)
    interaction = fake_discord.interaction(frieda(fake_discord), channel)
    await fake_discord.command("translate range", interaction, from_message=str(first.id), to_message=str(last.id))
    assert fake_model.requests[0].transcripts == [[
        {"author": "Mod", "text": "before", "ignored": True}, {"author": "Mod", "text": GERMAN_3, "ignored": True},
        {"id": 0, "author": "Frieda", "text": GERMAN, "requested": True}]]
    assert interaction.last.embed.description == "**Mod:** *(I don't translate this user)*\n**Frieda:** EN: " + GERMAN


def test_gap_lines():
    assert [gap_line(n, 50) for n in (1, 2, 49, 50, 80, None)] == [
        "... 1 more message ...", "... 2 more messages ...", "... 49 more messages ...", "... 50+ more messages ...",
        "... 50+ more messages ...", "... more messages ..."]
    assert gap_line(30, 30) == "... 30+ more messages ..."  # MAX_CONTEXT_MESSAGES 70: the page leaves 30 ids


def test_one_history_page_per_item():
    assert [earlier_limit(n) for n in (1, 5, 50, 70, 100, 150)] == [50, 50, 50, 30, 0, 0]


def test_gap_counts_come_from_the_items_earlier_ids():
    def transcript(earlier, max_context=5):
        items = [TranslationItem("a", context=(ContextMessage(1, "Ben", "x"),), message_id=2, channel_id=9),
                 TranslationItem("b", message_id=10, channel_id=9, earlier_ids=earlier)]
        return batch_payload(items, max_context)[0]["channels"][0]["transcript"]
    assert transcript((1, 2)) == [{"author": "Ben", "text": "x"}, {"id": 0, "text": "a"}, {"id": 1, "text": "b"}]  # 0
    assert transcript((2, 4, 6, 8))[2] == "... 3 more messages ..."
    assert transcript(tuple(range(3, 9)) + (2,))[2] == "... 6 more messages ..."
    assert transcript((4, 6))[2] == "... more messages ..."  # fewer ids than the limit, not reaching back: not known
    assert transcript(None)[2] == "... more messages ..."  # not taken
    assert transcript(tuple(range(3, 10)), max_context=93)[2] == "... 7+ more messages ..."  # the page left 7 ids
    assert len(transcript((2, 4), max_context=0)) == 3  # MAX_CONTEXT_MESSAGES 0: no gap lines


async def test_a_long_gap_reads_50_plus(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "1")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    earlier(fake_discord, channel, *[f"m{i}" for i in range(52)])
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.settle()
    [transcript] = fake_model.requests[0].transcripts
    assert transcript == [{"id": 0, "author": "Frieda", "text": GERMAN}, "... 50+ more messages ...", ctx("m51"),
                          {"id": 1, "author": "Frieda", "text": GERMAN_2}]


async def test_a_failed_fetch_gives_a_gap_line_without_a_number(flow_bot, fake_discord, fake_model, monkeypatch):
    from translatebot.bot import core
    real = core.gather_context

    async def refused_for_the_second(message, limit):  # as gather_context answers a Discord error: no messages
        return [] if message.content == GERMAN_2 else await real(message, limit)
    monkeypatch.setattr(core, "gather_context", refused_for_the_second)
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "1")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    earlier(fake_discord, channel, "x", "y")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.settle()
    assert fake_model.requests[0].transcripts == [[{"id": 0, "author": "Frieda", "text": GERMAN}, "... more messages ...",
                                                   {"id": 1, "author": "Frieda", "text": GERMAN_2}]]


async def test_gaps_are_counted_before_a_key_is_claimed(flow_bot, fake_discord, fake_model):
    """Verify round 2: no Discord call is made for a gap once the pack holds a key (history fails from then on)."""
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "1")
    fake_model.handler = echo_translator("EN: ")
    gate = hold_keys(flow_bot)
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, frieda(fake_discord), GERMAN)
    earlier(fake_discord, channel, "a", "b", "c", "d")
    await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
    await fake_discord.until(lambda: len(flow_bot._queue) == 2)
    channel.raise_on["history"] = RuntimeError("no history call after the flush")
    gate.set()
    await fake_discord.settle()
    assert fake_model.requests[0].transcripts == [[{"id": 0, "author": "Frieda", "text": GERMAN},
                                                   "... 3 more messages ...", ctx("d"),
                                                   {"id": 1, "author": "Frieda", "text": GERMAN_2}]]
    assert [p.embed.description for p in channel.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_2]


# --- P6: never trimmed ---

async def test_an_item_over_the_budget_is_sent_alone_and_whole(flow_bot, fake_discord, fake_model, caplog):
    cfg.MAX_CONTEXT_TOKENS = 100  # a call budget of 200 characters
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    long = "x" * 450
    earlier(fake_discord, channel, long, long)
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        await fake_discord.say(channel, frieda(fake_discord), GERMAN)
        await fake_discord.say(channel, frieda(fake_discord), GERMAN_2)
        await fake_discord.settle()
    first, second = fake_model.requests  # the second message did not fit with the first: it went in the next call
    assert first.transcripts == [[ctx(long), ctx(long), {"id": 0, "author": "Frieda", "text": GERMAN}]]
    assert [item["text"] for item in second.items] == [GERMAN_2]
    assert [e["text"] for e in second.transcripts[0]] == [long, long, GERMAN, GERMAN_2]  # its own context, whole
    warnings = [m for m in caplog.messages if "over the 200-character budget" in m]
    assert len(warnings) == 2 and warnings[0].startswith("A batch of 1 message(s) is ")
    assert [p.embed.description for p in channel.sent] == ["EN: " + GERMAN, "EN: " + GERMAN_2]


# --- P5: single requests and ranges ---

async def test_translate_text_goes_alone_and_names_its_context_setting(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "0")
    fake_model.reply_json({"translation": "Thanks", "source_language": "de"})
    channel = fake_discord.channels[3000]
    earlier(fake_discord, channel, "not sent")
    interaction = fake_discord.interaction(frieda(fake_discord), channel)
    await fake_discord.command("translate text", interaction, text="Danke")
    [request] = fake_model.requests
    assert request.payload == {"server": "Alpha", "channel": "general", "transcript": [{"id": 0, "text": "Danke"}],
                               "query": ""}
    assert "It comes without earlier messages (a server setting)." in request.system


async def test_a_range_is_one_transcript_with_the_messages_before_it(flow_bot, fake_discord, fake_model):
    flow_bot.guild_config.set(111, "MAX_CONTEXT_MESSAGES", "2")
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3000]
    earlier(fake_discord, channel, "b1", "b2", "b3")
    first = fake_discord.message(channel, frieda(fake_discord), GERMAN)
    flow_bot.cache.put(first.id, GERMAN, "en", TranslationResult("EN cached", "de"), flow_bot.revision_for(111))
    me = fake_discord.guilds[111].me
    fake_discord.message(channel, me, "")  # a bot post with no text: "…"
    last = fake_discord.message(channel, frieda(fake_discord), GERMAN_2)
    interaction = fake_discord.interaction(frieda(fake_discord), channel)
    await fake_discord.command("translate range", interaction, from_message=str(first.id), to_message=str(last.id))
    [request] = fake_model.requests
    bot_name = context.author_name(me)
    assert request.payload == {"server": "Alpha", "channels": [{"name": "general", "transcript": [
        ctx("b2"), ctx("b3"), {"author": "Frieda", "text": GERMAN}, {"author": bot_name, "text": "…"},
        {"id": 0, "author": "Frieda", "text": GERMAN_2, "requested": True}]}]}
