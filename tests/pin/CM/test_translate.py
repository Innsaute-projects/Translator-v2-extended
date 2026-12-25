"""Characterization (pin) tests for translatebot/commands/translate.py: the Translate menu and /translate message|text|range.

Task 15 (decisions.md 23) moved /translate message:/text:, /translateto and /translaterange to the subcommands."""
import types

import discord

from fakes.discord_fakes import forbidden
from translatebot.cache import TranslationResult
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute?"
BLURPLE = discord.Color.blurple().value
# embed.to_dict() of the installed discord.py always carries "flags": 0


def setup(fake_discord, guild=111, channel=3000, user=206):
    """(channel, member, new interaction by that member in that channel)."""
    ch = fake_discord.channels[channel]
    member = fake_discord.member_of(guild, user)
    return ch, member, fake_discord.interaction(member, ch)


def counters(bot, guild=111):
    stats = bot.stats.get(guild)
    return stats["total"], stats["api_calls"], stats["cache_hits"]


async def run_translate(fake_discord, interaction, **options):
    """/translate message when a `message` option is given, else /translate text."""
    await fake_discord.command("translate message" if "message" in options else "translate text", interaction, **options)
    return interaction


# --- Translate context menu ---

async def test_menu_in_unactivated_guild(flow_bot, fake_discord, fake_model):
    ch, frieda, interaction = setup(fake_discord, guild=333, channel=5000)
    message = fake_discord.message(ch, frieda, GERMAN)
    await fake_discord.context_menu("Translate", interaction, message)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "This server must be activated with `/password` first.", True)]
    assert fake_model.requests == []


async def test_menu_in_watched_thread_uses_parent_channel(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("WATCHED_CHANNEL_IDS", {3000})
    fake_model.translations("Hello", source="de")
    thread = fake_discord.channels[3100]
    frieda = fake_discord.member_of(111, 206)
    message = fake_discord.message(thread, frieda, GERMAN)
    interaction = fake_discord.interaction(frieda, thread)
    await fake_discord.context_menu("Translate", interaction, message)
    await fake_discord.settle()
    assert interaction.last.embed.description == "Hello"


async def test_menu_nothing_translatable(flow_bot, fake_discord, fake_model):
    ch, frieda, _ = setup(fake_discord)
    bot_message = fake_discord.message(ch, fake_discord.guilds[111].me, "I am a bot post")
    blank = fake_discord.message(ch, frieda, "   \n ")
    for message in (bot_message, blank):
        interaction = fake_discord.interaction(frieda, ch)
        await fake_discord.context_menu("Translate", interaction, message)
        assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
            ("response", "Nothing translatable in that message.", True)]
    assert fake_model.requests == []


async def test_menu_cache_hit_answers_with_flashlight_badge(flow_bot, fake_discord, fake_model):
    ch, frieda, interaction = setup(fake_discord)
    message = fake_discord.message(ch, frieda, GERMAN)
    flow_bot.cache.put(message.id, message.content, cfg.TARGET_LANGUAGE,
                       TranslationResult("Good morning, how are you all today?", "de", note="greeting"), flow_bot.revision_for(111))
    before = counters(flow_bot)

    await fake_discord.context_menu("Translate", interaction, message)

    assert interaction.response.deferred_ephemeral is True
    [reply] = interaction.replies
    assert (reply.kind, reply.ephemeral, reply.content) == ("followup", True, None)
    assert reply.embed.to_dict() == {
        "type": "rich", "flags": 0, "description": "Good morning, how are you all today?", "color": BLURPLE,
        "timestamp": message.created_at.isoformat(),
        "author": {"name": "🔦 Frieda  (de → en)", "icon_url": frieda.display_avatar.url},
        "fields": [
            {"name": "Original", "value": GERMAN, "inline": False},
            {"name": "Note", "value": "greeting", "inline": False},
            {"name": "Source", "value": f"[Jump to message]({message.jump_url})", "inline": False},
        ],
    }
    assert counters(flow_bot) == (before[0], before[1], before[2] + 1)  # pinned as-is: a cache hit is not counted as a translation
    assert fake_model.requests == [] and ch.sent == []


async def test_menu_cache_miss_is_queued_and_answered_ephemerally(flow_bot, fake_discord, fake_model):
    fake_model.translations("Good morning, how are you all today?", source="de")
    ch, frieda, interaction = setup(fake_discord)
    message = fake_discord.message(ch, frieda, GERMAN)
    before = counters(flow_bot)

    await fake_discord.context_menu("Translate", interaction, message)
    assert interaction.replies == []  # nothing yet: the message waits in the batch window
    await fake_discord.settle()

    [reply] = interaction.replies
    assert (reply.kind, reply.ephemeral) == ("followup", True)
    assert reply.embed.description == "Good morning, how are you all today?"
    assert reply.embed.author.name == "🔦 Frieda  (de → en)"
    assert fake_model.requests[0].payload == {"server": ch.guild.name, "channels": [  # task 37 (P5)
        {"name": ch.name, "transcript": [{"id": 0, "author": "Frieda", "text": GERMAN, "requested": True}]}]}
    assert ch.sent == []
    assert counters(flow_bot) == (before[0] + 1, before[1] + 1, before[2])
    cached = flow_bot.cache.get(message, cfg.TARGET_LANGUAGE, flow_bot.revision_for(111))
    assert cached.translation == "Good morning, how are you all today?"


# --- /translate message, /translate text ---

async def test_translate_in_unactivated_guild(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord, guild=333, channel=5000)
    await run_translate(fake_discord, interaction, text="Hallo")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "This server must be activated with `/password` first.", True)]


async def test_translate_language_too_long(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, text="Hallo", language="x" * 40)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "❌ `language` must be 30 characters or fewer.", True)]


async def test_translate_message_blank_is_refused(flow_bot, fake_discord, fake_model):
    # decisions.md 32: a blank value gets its own subcommand's reply (was the either/or text)
    ch, frieda, _ = setup(fake_discord)
    for options in ({"message": "  "}, {"message": " ", "query": "what is this?", "language": "fr"}):
        interaction = fake_discord.interaction(frieda, ch)
        await run_translate(fake_discord, interaction, **options)
        assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
            ("response", "❌ Provide a `message` (link or ID).", True)]
    assert fake_model.requests == []


async def test_translate_text_blank_is_refused(flow_bot, fake_discord, fake_model):
    # decisions.md 32
    ch, frieda, _ = setup(fake_discord)
    for options in ({"text": "  "}, {"text": "\n ", "query": "what is this?"}):
        interaction = fake_discord.interaction(frieda, ch)
        await run_translate(fake_discord, interaction, **options)
        assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
            ("response", "❌ Provide some `text` to translate.", True)]
    assert fake_model.requests == []


async def test_translate_blank_value_is_checked_after_activation_and_language(flow_bot, fake_discord):
    # same point in the flow as the old either/or check
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, message=" ", language="x" * 40)
    assert interaction.last.content == "❌ `language` must be 30 characters or fewer."
    _, _, unactivated = setup(fake_discord, guild=333, channel=5000)
    await run_translate(fake_discord, unactivated, text=" ")
    assert unactivated.last.content == "This server must be activated with `/password` first."


async def test_translate_text_longer_than_limit(flow_bot, fake_discord, set_constant):
    set_constant("MAX_INPUT_CHARS", 10)
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, text="x" * 11)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "❌ That's too long — please keep `text` under 10 characters.", True)]


async def test_translate_unparsable_link(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, message="https://discord.com/channels/111/3000/abc")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "❌ Couldn't find a message ID in that link.", True)]


async def test_translate_link_to_missing_message(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, message="123456")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "❌ Couldn't find that message, or you don't have access to it.", True)]


async def test_translate_link_to_channel_the_user_cannot_read(flow_bot, fake_discord):
    ch, frieda, interaction = setup(fake_discord)
    hidden = fake_discord.channels[3001]
    hidden.overrides[206] = discord.Permissions(view_channel=False)
    message = fake_discord.message(hidden, fake_discord.member_of(111, 205), GERMAN)
    await run_translate(fake_discord, interaction, message=f"https://discord.com/channels/111/3001/{message.id}")
    assert interaction.last.content == "❌ Couldn't find that message, or you don't have access to it."


async def test_translate_link_to_blank_message(flow_bot, fake_discord, fake_model):
    ch, frieda, interaction = setup(fake_discord)
    message = fake_discord.message(ch, frieda, "  ")
    await run_translate(fake_discord, interaction, message=str(message.id))
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "❌ That message has no text to translate.", True)]
    assert fake_model.requests == []


async def test_translate_link_only_goes_through_translate_message(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Good morning, how are you all today?", "source_language": "de", "note": "greeting"})
    ch, frieda, interaction = setup(fake_discord)
    fake_discord.message(ch, fake_discord.member_of(111, 205), "Hallo Frieda!")
    message = fake_discord.message(ch, frieda, GERMAN)
    before = counters(flow_bot)

    await run_translate(fake_discord, interaction, message=f"https://discord.com/channels/111/3000/{message.id}")

    assert fake_model.requests[0].payload == {"server": ch.guild.name, "channel": ch.name, "transcript": [  # task 37 (P5)
        {"author": "Mod", "text": "Hallo Frieda!"}, {"id": 0, "author": "Frieda", "text": GERMAN}], "query": ""}
    [reply] = interaction.replies
    assert (reply.kind, reply.ephemeral) == ("followup", True)
    assert reply.embed.to_dict() == {
        "type": "rich", "flags": 0, "description": "Good morning, how are you all today?", "color": BLURPLE,
        "timestamp": message.created_at.isoformat(),
        "author": {"name": "Frieda  (de → en)", "icon_url": frieda.display_avatar.url},
        "fields": [
            {"name": "Original", "value": GERMAN, "inline": False},
            {"name": "Note", "value": "greeting", "inline": False},
            {"name": "Source", "value": f"[Jump to message]({message.jump_url})", "inline": False},
        ],
    }
    assert counters(flow_bot) == (before[0] + 1, before[1] + 1, before[2])
    assert flow_bot.cache.get(message, "en", flow_bot.revision_for(111)).translation == "Good morning, how are you all today?"

    flow_bot.on_demand_cooldowns.clear()  # (D4) the shared cooldown is not what this test is about
    again = await run_translate(fake_discord, fake_discord.interaction(frieda, ch), message=str(message.id))
    assert again.last.embed.description == "Good morning, how are you all today?"  # second time: served from the cache
    assert len(fake_model.requests) == 1
    assert counters(flow_bot) == (before[0] + 2, before[1] + 1, before[2] + 1)


async def test_translate_link_and_query_sends_one_request_with_context(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "lol that was fun xD", "source_language": "de", "answer": "xD is a laughing face"})
    ch, frieda, interaction = setup(fake_discord)
    fake_discord.message(ch, fake_discord.member_of(111, 205), "Hallo Frieda!")
    message = fake_discord.message(ch, frieda, "lol das war lustig xD")
    before = counters(flow_bot)

    await run_translate(fake_discord, interaction, message=str(message.id), query="  what does xD mean?  ")

    assert fake_model.requests[0].payload == {"server": ch.guild.name, "channel": ch.name, "transcript": [  # task 37 (P5)
        {"author": "Mod", "text": "Hallo Frieda!"}, {"id": 0, "author": "Frieda", "text": "lol das war lustig xD"}],
        "query": "what does xD mean?"}
    embed = interaction.last.embed
    assert [(f.name, f.value) for f in embed.fields] == [
        ("Original", "lol das war lustig xD"), ("Answer", "xD is a laughing face"),
        ("Source", f"[Jump to message]({message.jump_url})")]
    assert embed.author.name == "Frieda  (de → en)"
    assert counters(flow_bot) == (before[0] + 1, before[1] + 1, before[2])
    assert flow_bot.cache.get(message, "en", flow_bot.revision_for(111)) is None  # a query answer is not cached


async def test_translate_text_with_query(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Thank you very much", "source_language": "de", "answer": "It is polite"})
    _, _, interaction = setup(fake_discord)
    before = counters(flow_bot)

    await run_translate(fake_discord, interaction, text="  Vielen Dank  ", query="is it polite?")

    assert fake_model.requests[0].payload == {  # task 37 (P5): typed text goes alone, no author or context
        "server": interaction.guild.name, "channel": interaction.channel.name,
        "transcript": [{"id": 0, "text": "Vielen Dank"}], "query": "is it polite?"}
    [reply] = interaction.replies
    assert reply.embed.to_dict() == {
        "type": "rich", "flags": 0, "description": "Thank you very much", "color": BLURPLE,
        "author": {"name": "Translate  (de → en)"},
        "fields": [{"name": "Original", "value": "Vielen Dank", "inline": False},
                   {"name": "Answer", "value": "It is polite", "inline": False}],
    }
    assert counters(flow_bot) == (before[0] + 1, before[1] + 1, before[2])


async def test_translate_text_model_failure(flow_bot, fake_discord, fake_model):
    fake_model.reply(status=500, times=2)  # both keys fail
    _, _, interaction = setup(fake_discord)
    before = counters(flow_bot)
    await run_translate(fake_discord, interaction, text="Vielen Dank")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "❌ Translation failed, try again in a moment.", True)]
    assert len(fake_model.requests) == 2
    assert counters(flow_bot) == (before[0], before[1] + 1, before[2])  # pinned as-is: a failed call still counts as an api call


async def test_translate_text_already_in_target_is_skipped(flow_bot, fake_discord, fake_model):
    fake_model.reply_json("SKIP")
    _, _, interaction = setup(fake_discord)
    before = counters(flow_bot)
    await run_translate(fake_discord, interaction, text="Good morning everyone")
    assert interaction.last.content == "Nothing to translate: it's already in `en`, or has no words to translate."
    assert (interaction.last.kind, interaction.last.ephemeral, interaction.last.embeds) == ("followup", True, [])
    assert counters(flow_bot) == (before[0], before[1] + 1, before[2])


async def test_translate_skip_by_same_source_language(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Good morning everyone", "source_language": "en"})
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, text="Good morning everyone")
    assert interaction.last.content == "Nothing to translate: it's already in `en`, or has no words to translate."


async def test_translate_with_query_is_not_skipped(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Good morning everyone", "source_language": "en", "answer": "A greeting"})
    _, _, interaction = setup(fake_discord)
    before = counters(flow_bot)
    await run_translate(fake_discord, interaction, text="Good morning everyone", query="what is this?")
    embed = interaction.last.embed
    # pinned as-is: with a query the skipped result (translation == original, source "en") is shown as a "translation" and counted
    assert (embed.description, embed.author.name) == ("Good morning everyone", "Translate  (en → en)")
    assert [(f.name, f.value) for f in embed.fields] == [("Original", "Good morning everyone"), ("Answer", "A greeting")]
    assert counters(flow_bot) == (before[0] + 1, before[1] + 1, before[2])


async def test_translate_language_argument_sets_the_target(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Merci beaucoup", "source_language": "de"})
    _, _, interaction = setup(fake_discord)
    await run_translate(fake_discord, interaction, text="Vielen Dank", language="  FR ")
    assert "fr" in fake_model.requests[0].system
    assert interaction.last.embed.author.name == "Translate  (de → fr)"
    assert interaction.last.embed.description == "Merci beaucoup"
    assert flow_bot.stats.get(111)["by_language"]["de"] == 1


async def test_translate_message_spanish_for_a_message(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Buenos dias a todos", "source_language": "de"})
    ch, frieda, interaction = setup(fake_discord)
    message = fake_discord.message(ch, frieda, GERMAN)

    await fake_discord.command("translate message", interaction, message=f" {message.id} ", language="Spanish")

    request = fake_model.requests[0]
    assert request.payload == {"server": ch.guild.name, "channel": ch.name,  # task 37 (P5)
                               "transcript": [{"id": 0, "author": "Frieda", "text": GERMAN}], "query": ""}
    assert "spanish" in request.system and "Spanish" not in request.system  # target is the lower-cased argument
    [reply] = interaction.replies
    assert reply.embed.author.name == "Frieda  (de → spanish)"
    assert reply.embed.description == "Buenos dias a todos"
    assert flow_bot.cache.get(message, "spanish", flow_bot.revision_for(111)).translation == "Buenos dias a todos"
    assert flow_bot.cache.get(message, "en", flow_bot.revision_for(111)) is None


async def test_translate_message_language_too_long(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord)
    await fake_discord.command("translate message", interaction, message="123", language="y" * 31)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "❌ `language` must be 30 characters or fewer.", True)]


# --- /translate range ---

def make_range(fake_discord, texts, ch=None, authors=(205, 206)):
    """Messages with the given texts, alternating authors; returns the messages."""
    ch = ch or fake_discord.channels[3000]
    messages = [fake_discord.message(ch, fake_discord.member_of(111, authors[i % len(authors)]), text)
                for i, text in enumerate(texts)]
    return messages


async def run_range(fake_discord, interaction, messages, **overrides):
    options = {"from_message": str(messages[0].id), "to_message": str(messages[-1].id)}
    options.update(overrides)
    await fake_discord.command("translate range", interaction, **options)
    return interaction


async def test_range_in_unactivated_guild(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord, guild=333, channel=5000)
    await fake_discord.command("translate range", interaction, from_message="1", to_message="2")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "This server must be activated with `/password` first.", True)]
    assert flow_bot.range_cooldowns == {} and flow_bot.range_queue_size == 0


async def test_range_success_then_cooldown_text(flow_bot, fake_discord, fake_model, monkeypatch):
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr("translatebot.commands.translate.time", types.SimpleNamespace(monotonic=lambda: clock.now))
    fake_model.translations("Hello", "World")
    ch, frieda, first = setup(fake_discord)
    messages = make_range(fake_discord, ["Hallo", "Welt"])
    await run_range(fake_discord, first, messages)
    assert flow_bot.range_cooldowns == {206: 1000.0} and flow_bot.range_queue_size == 0

    clock.now = 1015.5
    second = await run_range(fake_discord, fake_discord.interaction(frieda, ch), messages)
    assert [(s.kind, s.content, s.ephemeral) for s in second.sent] == [
        ("response", "⏱️ Please wait 45s before using this command again.", True)]
    assert flow_bot.range_cooldowns == {206: 1000.0} and flow_bot.range_queue_size == 0
    assert len(fake_model.requests) == 1

    clock.now = 1060.0  # exactly the cooldown later: usable again
    fake_model.translations("Hello", "World")
    third = await run_range(fake_discord, fake_discord.interaction(frieda, ch), messages)
    assert third.last.embed.author.name == "Range: 2 messages → en"
    assert flow_bot.range_cooldowns == {206: 1060.0}


async def test_range_cooldown_is_per_user(flow_bot, fake_discord, fake_model):
    fake_model.translations("Hello")
    ch, frieda, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Hallo"])
    await run_range(fake_discord, interaction, messages)
    fake_model.translations("Hello")
    mod_call = await run_range(fake_discord, fake_discord.interaction(fake_discord.member_of(111, 205), ch), messages)
    assert mod_call.last.embed.author.name == "Range: 1 messages → en"
    assert sorted(flow_bot.range_cooldowns) == [205, 206]


async def test_range_queue_full(flow_bot, fake_discord, set_constant):
    set_constant("RANGE_QUEUE_MAX", 0)
    _, _, interaction = setup(fake_discord)
    await fake_discord.command("translate range", interaction, from_message="1", to_message="2")
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("response", "⏱️ The range-translate queue is full (0 pending). Try again in a minute.", True)]
    assert flow_bot.range_cooldowns == {} and flow_bot.range_queue_size == 0


async def test_range_bad_input_refunds_the_cooldown(flow_bot, fake_discord):
    ch, frieda, first = setup(fake_discord)
    await fake_discord.command("translate range", first, from_message="nope", to_message="5")
    assert [(s.kind, s.content, s.ephemeral) for s in first.sent] == [
        ("defer", None, True), ("followup", "❌ Couldn't parse message IDs from those links.", True)]
    assert flow_bot.range_cooldowns == {206: float("-inf")}  # the refund restores the previous "never used"
    assert flow_bot.range_queue_size == 0

    second = fake_discord.interaction(frieda, ch)
    await fake_discord.command("translate range", second, from_message="5", to_message="oops")
    assert second.last.content == "❌ Couldn't parse message IDs from those links."  # not on cooldown
    assert flow_bot.range_cooldowns == {206: float("-inf")}


async def test_range_unreadable_channel(flow_bot, fake_discord):
    ch, frieda, interaction = setup(fake_discord)
    hidden = fake_discord.channels[3001]
    hidden.overrides[206] = discord.Permissions(view_channel=False)
    link = "https://discord.com/channels/111/3001/"
    await fake_discord.command("translate range", interaction, from_message=link + "10", to_message=link + "20")
    assert interaction.last.content == "❌ Couldn't find that channel, or you don't have access to it."
    assert interaction.last.ephemeral is True
    assert flow_bot.range_cooldowns == {206: float("-inf")} and flow_bot.range_queue_size == 0


async def test_range_current_channel_without_read_permission(flow_bot, fake_discord):
    ch, frieda, _ = setup(fake_discord)
    interaction = fake_discord.interaction(frieda, ch, permissions=discord.Permissions(view_channel=True))
    await fake_discord.command("translate range", interaction, from_message="10", to_message="20")
    assert interaction.last.content == "❌ Couldn't find that channel, or you don't have access to it."


async def test_range_history_failure(flow_bot, fake_discord):
    ch, frieda, interaction = setup(fake_discord)
    ch.raise_on["history"] = forbidden()
    await fake_discord.command("translate range", interaction, from_message="10", to_message="20")
    assert interaction.last.content == "❌ Couldn't fetch messages: 403 Missing Permissions (error code: 0): Missing Permissions"
    assert flow_bot.range_cooldowns == {206: float("-inf")} and flow_bot.range_queue_size == 0


async def test_range_empty(flow_bot, fake_discord):
    _, _, interaction = setup(fake_discord)
    await fake_discord.command("translate range", interaction, from_message="10", to_message="20")
    assert interaction.last.content == "❌ No messages found in that range."
    assert flow_bot.range_cooldowns == {206: float("-inf")}


async def test_range_too_many_messages(flow_bot, fake_discord, set_constant):
    set_constant("RANGE_MAX_MESSAGES", 2)
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["eins", "zwei", "drei"])
    await run_range(fake_discord, interaction, messages)
    assert interaction.last.content == "❌ That range has more than 2 messages. Please shorten it."
    assert flow_bot.range_cooldowns == {206: float("-inf")}


async def test_range_exactly_the_maximum_is_allowed_and_ends_may_be_swapped(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("RANGE_MAX_MESSAGES", 2)
    fake_model.translations("one", "two")
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["eins", "zwei"])
    await run_range(fake_discord, interaction, messages, from_message=str(messages[1].id), to_message=str(messages[0].id))
    assert interaction.last.embed.description == "**Mod:** one\n**Frieda:** two"
    assert [m["text"] for m in fake_model.requests[0].items] == ["eins", "zwei"]


async def test_range_over_budget(flow_bot, fake_discord, fake_model):
    cfg.MAX_CONTEXT_TOKENS = 10  # the budget floors at 200 characters
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["a" * 100, "b" * 100, "c" * 100])
    await run_range(fake_discord, interaction, messages)
    assert interaction.last.content == (
        "❌ That range is ~420 chars (~105 tokens), but the cap is 200 chars (~10 tokens).\n"
        "Roughly the last **1** messages would fit. Please shorten the range."
    )  # pinned as-is: "~10 tokens" is the setting, but the real cap is the 200-char floor (~50 tokens); "last" fit count is just a count
    assert fake_model.requests == []
    assert flow_bot.range_cooldowns == {206: float("-inf")} and flow_bot.range_queue_size == 0


async def test_range_mixed_cached_uncached_and_blank(flow_bot, fake_discord, fake_model):
    fake_model.translations("Two", "Three", source="de")
    ch, frieda, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Eins", "  ", "Zwei", "Drei"])
    flow_bot.cache.put(messages[0].id, "Eins", "en", TranslationResult("One", "de"), flow_bot.revision_for(111))
    before = counters(flow_bot)

    await run_range(fake_discord, interaction, messages)

    assert [(s.kind, s.ephemeral) for s in interaction.sent] == [("defer", True), ("followup", True)]
    # Task 37 (P5): one transcript of the range; the cached and blank messages are context.
    assert fake_model.requests[0].payload == {"server": ch.guild.name, "channels": [{"name": ch.name, "transcript": [
        {"author": "Mod", "text": "Eins"}, {"author": "Frieda", "text": "…"},
        {"id": 0, "author": "Mod", "text": "Zwei", "requested": True},
        {"id": 1, "author": "Frieda", "text": "Drei", "requested": True}]}]}
    assert interaction.last.embed.to_dict() == {
        "type": "rich", "flags": 0, "color": BLURPLE,
        "description": "**Mod:** One\n**Frieda:** *(no text)*\n**Mod:** Two\n**Frieda:** Three",
        "author": {"name": "Range: 4 messages → en"},
    }
    assert counters(flow_bot) == (before[0] + 3, before[1] + 1, before[2] + 1)  # BH-CM-10: each line shown counts
    assert flow_bot.cache.get(messages[2], "en", flow_bot.revision_for(111)).translation == "Two"
    assert flow_bot.cache.get(messages[3], "en", flow_bot.revision_for(111)).translation == "Three"
    assert flow_bot.cache.get(messages[1], "en", flow_bot.revision_for(111)) is None
    assert flow_bot.range_queue_size == 0 and flow_bot.range_cooldowns[206] != float("-inf")


async def test_range_all_cached_makes_no_api_call(flow_bot, fake_discord, fake_model):
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Eins", "Zwei"])
    for message, text in zip(messages, ("One", "Two")):
        flow_bot.cache.put(message.id, message.content, "en", TranslationResult(text, "de"), flow_bot.revision_for(111))
    before = counters(flow_bot)
    await run_range(fake_discord, interaction, messages)
    assert interaction.last.embed.description == "**Mod:** One\n**Frieda:** Two"
    assert fake_model.requests == []
    assert counters(flow_bot) == (before[0] + 2, before[1], before[2] + 2)  # BH-CM-10: cached lines count too


async def test_range_all_fail(flow_bot, fake_discord, fake_model):
    fake_model.reply(status=500, times=2)
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Eins", "Zwei"])
    before = counters(flow_bot)
    await run_range(fake_discord, interaction, messages)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "❌ Translation failed, try again in a moment.", True)]
    assert flow_bot.range_cooldowns == {206: float("-inf")}  # refunded
    assert flow_bot.range_queue_size == 0
    assert counters(flow_bot) == (before[0], before[1] + 1, before[2])


async def test_range_nothing_needs_translating_keeps_the_cooldown(flow_bot, fake_discord, fake_model):
    fake_model.reply_json("SKIP")
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Good morning", "Thanks"])
    await run_range(fake_discord, interaction, messages)
    assert [(s.kind, s.content, s.ephemeral) for s in interaction.sent] == [
        ("defer", None, True), ("followup", "Nothing to translate: it's already in `en`, or has no words to translate.", True)]
    assert flow_bot.range_cooldowns[206] != float("-inf") and flow_bot.range_queue_size == 0
    assert flow_bot.cache.get(messages[0], "en", flow_bot.revision_for(111)) is None


async def test_range_only_blank_messages_needs_nothing(flow_bot, fake_discord, fake_model):
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["  ", "\n"])
    await run_range(fake_discord, interaction, messages)
    assert interaction.last.content == "Nothing to translate: it's already in `en`, or has no words to translate."
    assert fake_model.requests == []


async def test_range_note_is_appended_in_italics_and_truncated(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translations": [
        {"id": 0, "translation": "Hi", "source_language": "de", "note": "friendly greeting"},
        {"id": 1, "translation": "T" * 250, "source_language": "de", "note": "n" * 150},
    ]})
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Hallo", "Lang"])
    await run_range(fake_discord, interaction, messages)
    assert interaction.last.embed.description == (
        "**Mod:** Hi *(friendly greeting)*\n"
        f"**Frieda:** {'T' * 197}... *({'n' * 97}...)*"
    )


async def test_range_missing_entry_counts_as_skipped_and_other_failure_shows_in_footer(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translations": [
        {"id": 0, "translation": "One", "source_language": "de"},
        {"id": 1, "translation": "", "source_language": "de"},  # empty translation: failed
        # id 2 is missing: a failure too (W2-3, BH-TX-9), counted in the footer
    ]})
    _, _, interaction = setup(fake_discord)
    messages = make_range(fake_discord, ["Eins", "Zwei", "Drei"])
    await run_range(fake_discord, interaction, messages)
    embed = interaction.last.embed
    assert embed.to_dict() == {
        "type": "rich", "flags": 0, "color": BLURPLE,
        "description": "**Mod:** One\n**Frieda:** Zwei *(translation failed)*\n**Mod:** Drei *(translation failed)*",
        "author": {"name": "Range: 3 messages → en"},
        "footer": {"text": "2 message(s) couldn't be translated. Try again in a moment."},
    }
    assert flow_bot.range_cooldowns[206] != float("-inf")  # partial success keeps the cooldown
    assert flow_bot.cache.get(messages[1], "en", flow_bot.revision_for(111)) is None


async def test_range_long_output_is_split_with_author_first_and_footer_last(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("RANGE_MAX_MESSAGES", 40)
    cfg.MAX_CONTEXT_TOKENS = 100000
    texts = [f"Nachricht {i:02d}" for i in range(30)]
    messages = make_range(fake_discord, texts, authors=(206,))
    long_line = "x" * 200
    fake_model.reply_json({"translations": [
        # item 29 is left out of the reply: it fails (W2-3), like item 28
        {"id": i, "translation": "" if i == 28 else f"{i:02d} {long_line}", "source_language": "de"} for i in range(29)]})
    _, _, interaction = setup(fake_discord)
    await run_range(fake_discord, interaction, messages)

    embeds = [s.embed for s in interaction.replies]
    assert len(embeds) == 2
    first, last = embeds
    # each line is "**Frieda:** " (12) + 200 (truncated to 197 + "...") = 212 chars + newline; 18 lines fit in 4000 (18 * 213 = 3834)
    assert first.description.count("\n") == 17 and last.description.count("\n") == 11  # the 2 failed have lines too
    assert len(first.description) <= 4000 and len(last.description) <= 4000
    assert first.author.name == "Range: 30 messages → en"  # counts all lines, over both embeds
    assert last.author is None or last.author.name is None
    assert first.footer is None or first.footer.text is None
    assert last.footer.text == "2 message(s) couldn't be translated. Try again in a moment."
    assert first.description.startswith("**Frieda:** 00 " + "x" * 194 + "...")
    assert last.description.endswith("**Frieda:** Nachricht 29 *(translation failed)*")
    assert flow_bot.range_queue_size == 0
