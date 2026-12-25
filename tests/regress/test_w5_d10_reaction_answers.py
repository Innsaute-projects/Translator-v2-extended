"""decisions.md W5-D10: who reacted is answered on every path, failure answers don't pile up, and answers go where the
translation would have gone."""
import pytest

from fakes import forbidden, http_error
from translatebot.bot.batching import PendingMessage
from translatebot.config import REACTION_FAILURE_SECONDS, cfg
from translatebot.text import _cut_markdown

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
ENGLISH = "Good morning, how are you all today? I hope you slept well."
NOTHING = "Nothing to translate: it's already in `en`, or has no words to translate."
FAILED = "❌ Couldn't translate that right now. Please try again in a moment."
CRASHED = "❌ Something went wrong while translating that. Please try again in a moment."


def write(fake_discord, text, channel_id=3002):
    return fake_discord.message(fake_discord.channels[channel_id], fake_discord.member_of(111, 206), text)


async def react(fake_discord, message, user_id=205):
    await fake_discord.react(message, fake_discord.member_of(111, user_id))


def log_channel(bot, fake_discord):
    cfg.LOG_CHANNEL_ID = 3000
    bot.guild_config.set(111, "LOG_CHANNEL_ID", "3000")
    return fake_discord.channels[3000]


async def hand_over(bot, fake_discord, fake_model):
    """A reaction whose message was edited during its call hands its request to the waiting auto-translation. Returns
    the message once the model is translating the edited text."""
    cfg.BATCH_WINDOW_SECONDS = 0.4
    fake_model.reply_json({"translation": "old", "source_language": "de"}, delay=0.1)
    fake_model.translations("new", source="de", delay=0.3)
    message = await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)
    bot._spawn(react(fake_discord, message))
    await fake_discord.until(lambda: fake_model.requests)
    message.content = GERMAN_2
    await fake_discord.until(lambda: len(fake_model.requests) == 2)
    return message


async def test_a_handed_over_reaction_is_named_in_the_post(flow_bot, fake_discord, fake_model):
    message = await hand_over(flow_bot, fake_discord, fake_model)
    await fake_discord.settle()
    [post] = message.channel.sent
    assert post.embed.description == "new" and "Requested by" in post.embed.footer.text


@pytest.mark.parametrize("change", ["now English", "author muted"])
async def test_a_handed_over_reaction_survives_the_auto_translation_being_dropped(flow_bot, fake_discord, fake_model,
                                                                                  change):
    message = await hand_over(flow_bot, fake_discord, fake_model)
    if change == "now English":
        message.content = ENGLISH
        fake_model.translations("SKIP", source="en")
    else:
        message.content = GERMAN
        flow_bot.mute.mute(111, 206, None)
        fake_model.translations("SKIP", source="en")
    await fake_discord.settle()
    [answer] = message.channel.sent
    assert answer.content == NOTHING and answer.message.reference.message_id == message.id


async def test_a_merged_request_keeps_who_reacted(fake_discord):
    message = write(fake_discord, GERMAN)
    auto = PendingMessage(message, "de")
    auto.absorb(PendingMessage(message, forced=True, public=True, requested_by="Mod"))
    assert auto.requested_by == "Mod" and auto.asked and auto.posts_publicly


async def test_a_crashed_call_answers_the_reaction(flow_bot, fake_discord, monkeypatch):
    log = log_channel(flow_bot, fake_discord)

    async def boom(*args, **kwargs):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(flow_bot.api, "translate_single", boom)
    message = write(fake_discord, GERMAN)
    await react(fake_discord, message)
    assert [sent.content for sent in message.channel.sent] == [CRASHED]
    assert "RuntimeError: kaputt" in log.sent[0].embed.description


async def test_a_crashed_batch_answers_a_reaction_in_it(flow_bot, fake_discord):
    message = write(fake_discord, GERMAN)
    await flow_bot._fail_all([PendingMessage(message, "de", requested_by="Mod")], "⚠️ crash", 111)
    assert [sent.content for sent in message.channel.sent] == [CRASHED]


async def test_failure_answers_do_not_pile_up(flow_bot, fake_discord, fake_model):
    fake_model.handler = lambda request: {"translation": "", "source_language": "de"}
    message = write(fake_discord, GERMAN)
    for user_id in (205, 201, 202):
        await react(fake_discord, message, user_id)
    [answer] = message.channel.sent
    assert answer.content == FAILED and answer.extra["delete_after"] == REACTION_FAILURE_SECONDS
    flow_bot._reaction_failures[message.id] -= REACTION_FAILURE_SECONDS  # a minute later it is gone
    flow_bot.on_demand_cooldowns.clear()
    await react(fake_discord, message)
    assert len(message.channel.sent) == 2


async def test_a_failure_answer_that_was_not_posted_does_not_count(flow_bot, fake_discord):
    message = write(fake_discord, GERMAN)
    pending = PendingMessage(message, forced=True, public=True, requested_by="Mod")
    message.channel.raise_on["send"] = http_error(500)
    assert not await flow_bot._answer_reaction(pending, FAILED, failure=True)
    del message.channel.raise_on["send"]
    assert await flow_bot._answer_reaction(pending, FAILED, failure=True)


async def test_answers_ping_nobody_and_stay(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": ENGLISH, "source_language": "en"})
    message = write(fake_discord, ENGLISH)
    await react(fake_discord, message)
    [answer] = message.channel.sent
    assert answer.content == NOTHING and answer.extra["mention_author"] is False
    assert answer.extra["allowed_mentions"].to_dict() == {"parse": []} and answer.extra["delete_after"] is None


@pytest.mark.parametrize("state", ["closing", "deleted"])
async def test_no_answer_when_closing_or_the_message_is_gone(flow_bot, fake_discord, state):
    message = write(fake_discord, GERMAN)
    if state == "closing":
        flow_bot._closing = True
    else:
        flow_bot._deleted.remember(message.id)
    pending = PendingMessage(message, forced=True, public=True, requested_by="Mod")
    assert await flow_bot._answer_reaction(pending, NOTHING) is False and message.channel.sent == []
    flow_bot._closing = False


async def test_a_message_that_cannot_be_read_alerts_the_log_channel(flow_bot, fake_discord):
    log = log_channel(flow_bot, fake_discord)
    message = write(fake_discord, GERMAN)
    message.channel.raise_on["fetch_message"] = forbidden()
    await react(fake_discord, message)
    [alert] = log.sent
    assert "<#3002>" in alert.embed.description and "Read Message History" in alert.embed.description


async def test_a_message_without_text_does_not_use_up_the_cooldown(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": ENGLISH, "source_language": "de"})
    image, message = write(fake_discord, ""), write(fake_discord, GERMAN)
    await react(fake_discord, image)
    await react(fake_discord, message)
    assert message.channel.sent[-1].embed.description == ENGLISH


@pytest.mark.parametrize("excluded", [False, True])
async def test_answers_go_where_the_translation_would(flow_bot, fake_discord, fake_model, excluded):
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3000")
    if excluded:
        flow_bot.auto_translate.set_excluded(111, 3002, True)
    fake_model.reply_json({"translation": ENGLISH, "source_language": "en"})
    message = write(fake_discord, ENGLISH)
    await react(fake_discord, message)
    source, dedicated = message.channel.sent, fake_discord.channels[3000].sent
    if excluded:
        assert [sent.content for sent in source] == [NOTHING] and dedicated == []
    else:
        assert source == [] and [sent.content for sent in dedicated] == [f"{message.jump_url} {NOTHING}"]
        assert dedicated[0].extra["allowed_mentions"].to_dict() == {"parse": []}


async def test_a_range_of_ignored_users_says_so(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("IGNORED_USER_IDS", {206})
    messages = [write(fake_discord, GERMAN, 3000), write(fake_discord, GERMAN_2, 3000)]
    asked = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("translate range", asked, from_message=str(messages[0].id), to_message=str(messages[1].id))
    assert asked.last.content == "❌ I don't translate the users who wrote the messages in that range."
    assert fake_model.requests == []


@pytest.mark.parametrize("text, shown", [
    ("use `print()` here", "use `print()` here"),  # closed code stays code
    ("```py\nx = 1\n```", "```py\nx = 1\n```"),
    ("``a ` b``", "``a ` b``"),
    ("```py\n" + "x" * 50 + "\n```", "\\`\\`\\`py\n" + "x" * 11 + "..."),  # cut open: escaped
    ("a lone ` tick", "a lone \\` tick"),
])
def test_cut_markdown_leaves_no_code_open(text, shown):
    assert _cut_markdown(text, 20) == shown


async def test_a_cut_code_block_in_a_range_does_not_swallow_the_next_line(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translations": [
        {"id": 0, "translation": "```py\n" + "x = 1\n" * 60 + "```", "source_language": "de"},
        {"id": 1, "translation": "second", "source_language": "de"}]})
    messages = [write(fake_discord, GERMAN, 3000), write(fake_discord, GERMAN_2, 3000)]
    asked = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("translate range", asked, from_message=str(messages[0].id), to_message=str(messages[1].id))
    description = asked.last.embed.description
    assert "```" not in description and description.endswith("**Frieda:** second")
