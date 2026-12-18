"""BH-BT-6: an edit translated while a newer edit already waits is not posted; only the latest text is."""
import asyncio

from fakes.model import echo_translator
from translatebot.bot import core

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."


async def test_in_flight_edit_is_not_posted_when_a_newer_edit_waits(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    for key in flow_bot.keys.keys[1:]:  # one key: the newer edit waits in the queue while the older one is sent
        key.disabled_reason = "HTTP 401"
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    fake_model.translations("EN: " + GERMAN_2, delay=0.5)
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.until(lambda: fake_model.in_flight == 1)
    flow_bot.on_demand_cooldowns.clear()  # not held by the author's edit cooldown
    await fake_discord.edit(message, GERMAN_3)
    await fake_discord.settle()
    assert [post.embed.description for post in channel.sent[1:]] == ["EN: " + GERMAN_3]


async def test_result_arriving_while_the_newer_edit_awaits_its_context_is_not_posted(flow_bot, fake_discord, fake_model,
                                                                                    monkeypatch):
    fake_model.handler = echo_translator("EN: ")
    for key in flow_bot.keys.keys[1:]:
        key.disabled_reason = "HTTP 401"
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    real = core.gather_context

    async def slow_for_the_newer_edit(msg, limit):
        if msg.content == GERMAN_3:
            await asyncio.sleep(1.0)  # the older edit's result (0.3 s) arrives meanwhile
        return await real(msg, limit)
    monkeypatch.setattr(core, "gather_context", slow_for_the_newer_edit)
    fake_model.translations("EN: " + GERMAN_2, delay=0.3)
    await fake_discord.edit(message, GERMAN_2)
    await fake_discord.until(lambda: fake_model.in_flight == 1)
    flow_bot.on_demand_cooldowns.clear()
    await fake_discord.edit(message, GERMAN_3)
    await fake_discord.settle()
    assert [post.embed.description for post in channel.sent[1:]] == ["EN: " + GERMAN_3]


async def test_a_queued_request_taken_out_by_a_failed_flush_is_told(flow_bot, fake_discord, fake_model, monkeypatch):
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3001]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: channel.sent)
    flow_bot.cache.invalidate(message.id)
    for key in flow_bot.keys.keys:  # every key busy: requests wait in the queue
        key.busy = True
    asker = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", asker, message)
    await fake_discord.until(lambda: len(flow_bot._queue) == 1)

    async def broken(msg, limit):
        raise RuntimeError("no context")
    monkeypatch.setattr(core, "gather_context", broken)
    await fake_discord.edit(message, GERMAN_2)  # takes the queued request out to rebuild it, then the flush fails
    await fake_discord.until(lambda: any(sent.kind == "followup" for sent in asker.sent))
    assert asker.last.content == "❌ Something went wrong while translating that. Please try again in a moment."
