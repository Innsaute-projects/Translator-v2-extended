"""decisions.md W5-D8: a translation someone asked for is never silently left out, on the batch paths too (the Translate
menu and /translate range; the reaction is in tests/pin/BT/test_core.py)."""
from translatebot.config import cfg

MIXED, ENGLISH = "bro ye kaam nahi kar raha, pls check", "bro this is not working, please check"
NOTHING = "Nothing to translate: it's already in `en`, or has no words to translate."


def one(translation, source="en"):
    return {"translations": [{"id": 0, "translation": translation, "source_language": source}]}


def marks(request):
    return [entry.get("requested", False) for transcript in request.transcripts for entry in transcript if "id" in entry]


async def test_the_menu_shows_a_translation_labelled_as_the_target(flow_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS = 0.05
    fake_model.reply_json(one(ENGLISH))
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), MIXED)
    asked = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", asked, message)
    await fake_discord.until(lambda: asked.replies)
    assert asked.last.embed.description == ENGLISH
    assert marks(fake_model.requests[0]) == [True]
    assert "SKIP it only when it is already entirely in English" in fake_model.requests[0].system


async def test_a_menu_request_merged_with_an_auto_translation_stays_requested(flow_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS = 0.2
    fake_model.reply_json(one(ENGLISH))
    channel = fake_discord.channels[3001]  # auto-translation is on
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206),
                                     "Guten Morgen, wie geht es euch allen heute?")
    asked = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", asked, message)
    await fake_discord.until(lambda: asked.replies)
    assert asked.last.embed.description == ENGLISH
    assert [marks(request) for request in fake_model.requests] == [[True]]


async def test_an_auto_translation_is_not_marked_and_still_skips_by_label(flow_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS = 0.05
    fake_model.reply_json(one(ENGLISH))
    channel = fake_discord.channels[3001]
    await fake_discord.say(channel, fake_discord.member_of(111, 206), "Guten Morgen, wie geht es euch allen heute?")
    await fake_discord.until(lambda: fake_model.requests)
    await fake_discord.settle()
    assert marks(fake_model.requests[0]) == [False] and channel.sent == []


async def test_a_range_lists_every_message(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translations": [
        {"id": 0, "translation": ENGLISH, "source_language": "en"},
        {"id": 1, "translation": "SKIP", "source_language": "en"}]})
    channel = fake_discord.channels[3000]
    author = fake_discord.member_of(111, 206)
    messages = [fake_discord.message(channel, author, text) for text in (MIXED, "see you\nthere", "")]
    asked = fake_discord.interaction(author, channel)
    await fake_discord.command("translate range", asked, from_message=str(messages[0].id),
                               to_message=str(messages[-1].id))
    assert asked.last.embed.description.split("\n") == [
        f"**Frieda:** {ENGLISH}", "**Frieda:** see you there *(nothing to translate)*", "**Frieda:** *(no text)*"]
    assert marks(fake_model.requests[0]) == [True, True]
