"""Characterization of context.py (task 7). Describes current behaviour, odd results included."""
import discord
import pytest

from translatebot import context
from translatebot.config import cfg


@pytest.fixture
def world(fake_discord):
    class World:
        d = fake_discord
        guild = fake_discord.guilds[111]
        channel = fake_discord.channels[3000]
        frieda = fake_discord.member_of(111, 206)
        ana = fake_discord.member_of(111, 201)
        bot = fake_discord.guilds[111].me

        def say(self, author, text, **kw):
            return fake_discord.message(self.channel, author, text, **kw)

        def bot_embed(self, description, content=""):
            return fake_discord.message(self.channel, self.bot, content, embeds=[discord.Embed(description=description)])
    return World()


def names(messages):
    return [m.content for m in messages]


# -- _is_own_message / _context_text ---------------------------------------------------------

def test_is_own_message(world):
    assert context._is_own_message(world.say(world.bot, "x")) is True
    assert context._is_own_message(world.say(world.frieda, "x")) is False


def test_is_own_message_without_guild_is_false(fake_discord):
    dm_like = fake_discord.message(fake_discord.channels[3000], fake_discord.users[206], "x")
    dm_like.guild = None
    assert context._is_own_message(dm_like) is False


def test_context_text_plain_content_wins(world):
    assert context._context_text(world.say(world.frieda, "hello")) == "hello"
    assert context._context_text(world.say(world.frieda, "hello"), with_embeds=False) == "hello"


def test_context_text_returns_untrimmed_content(world):
    assert context._context_text(world.say(world.frieda, "  hi  ")) == "  hi  "


def test_context_text_whitespace_content_without_embeds_flag_is_returned_raw(world):
    assert context._context_text(world.say(world.frieda, "   "), with_embeds=False) == "   "


def test_context_text_others_embed_only_is_empty(world):
    other = fake_discord_message = world.d.message(world.channel, world.frieda, "", embeds=[discord.Embed(description="e")])
    assert context._context_text(other) == "" and fake_discord_message is other


def test_context_text_own_embed_translation(world):
    assert context._context_text(world.bot_embed("  Good morning  ")) == "Good morning"
    assert context._context_text(world.bot_embed("Good morning"), with_embeds=False) == ""


@pytest.mark.parametrize("description", ["[translation failed]", "[empty translation]", "", "   "])
def test_context_text_own_failure_or_empty_embed_is_skipped(world, description):
    assert context._context_text(world.bot_embed(description)) == ""


def test_context_text_uses_first_usable_embed(world):
    message = world.d.message(world.channel, world.bot, "", embeds=[
        discord.Embed(description="[translation failed]"), discord.Embed(description="second"), discord.Embed(description="third")])
    assert context._context_text(message) == "second"


# -- _context_length / _trim_oldest / format_context -----------------------------------------

def test_context_length_is_the_formatted_line_plus_its_newline(world):
    """BH-ST-13: the length is that of the line format_context writes ("name: text", text cut to 500, "…" if empty)."""
    message = world.say(world.frieda, "12345")
    assert context._context_length(message, True) == len("Frieda: 12345") + 1
    assert context._context_length(world.bot_embed("abc"), False) == len(world.bot.display_name + ": …") + 1
    assert context._context_length(world.say(world.frieda, "x" * 600), True) == len("Frieda: ") + 500 + 1


def test_trim_oldest_drops_from_the_front_in_place(world):
    messages = [world.say(world.frieda, "a" * 10) for _ in range(3)]  # 20 each
    budget = 40
    result = context._trim_oldest(messages, budget)
    assert result is messages and len(messages) == 2


def test_trim_oldest_budget_edge_and_zero(world):
    messages = [world.say(world.frieda, "a" * 10) for _ in range(2)]  # 19 each ("Frieda: " + 10 + newline)
    assert len(context._trim_oldest(list(messages), 38)) == 2   # exactly the budget stays
    assert len(context._trim_oldest(list(messages), 37)) == 1
    assert context._trim_oldest(list(messages), 0) == []
    assert context._trim_oldest([], 5) == []


def test_format_context(world):
    messages = [world.say(world.frieda, "line one\nline two"), world.say(world.ana, ""), world.bot_embed("Hi"),
                world.say(world.frieda, "x" * 600)]
    lines = context.format_context(messages).split("\n")
    assert lines == ["Frieda: line one line two", "Ana: …", f"{world.bot.display_name}: Hi", "Frieda: " + "x" * 500]


def test_format_context_without_embeds_and_empty(world):
    assert context.format_context([world.bot_embed("Hi")], with_embeds=False) == f"{world.bot.display_name}: …"
    assert context.format_context([]) == ""


# -- gather_context --------------------------------------------------------------------------

# Task 37 (decisions.md P5): reply chains are no longer gathered. gather_context is the MAX_CONTEXT_MESSAGES
# messages just before the message, reply or not, never trimmed to a budget (P6); a reply's target is quoted
# separately by reply_quote.

async def test_gather_context_ignores_the_reply_chain(world):
    first = world.say(world.ana, "one")
    second = world.say(world.frieda, "two", reply_to=first)
    third = world.say(world.ana, "three", reply_to=second)
    world.say(world.frieda, "unrelated")
    current = world.say(world.frieda, "now", reply_to=third)
    assert names(await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES)) == ["one", "two", "three", "unrelated"]


async def test_gather_context_without_reply_uses_previous_messages(world):
    for text in ["a", "b", "c"]:
        world.say(world.ana, text)
    current = world.say(world.frieda, "now")
    world.say(world.ana, "later")  # after the message: not included
    assert names(await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES)) == ["a", "b", "c"]


async def test_gather_context_history_is_capped_at_max_context_messages(world):
    cfg.MAX_CONTEXT_MESSAGES = 2
    for text in ["a", "b", "c"]:
        world.say(world.ana, text)
    current = world.say(world.frieda, "now")
    assert names(await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES)) == ["b", "c"]


async def test_gather_context_zero_max_means_no_context(world):
    cfg.MAX_CONTEXT_MESSAGES = 0
    world.say(world.ana, "a")
    current = world.say(world.frieda, "now")
    assert await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES) == []


async def test_gather_context_history_error_gives_empty(world):
    world.channel.raise_on["history"] = discord.HTTPException(type("R", (), {"status": 500, "reason": "x"})(), "boom")
    current = world.say(world.frieda, "now")
    assert await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES) == []


async def test_gather_context_is_never_trimmed_to_the_budget(world):
    cfg.MAX_CONTEXT_TOKENS = 50  # the call budget would be max(200, 50 * 4) = 200 chars
    for text in ["a" * 100, "b" * 100, "c" * 100]:
        world.say(world.ana, text)
    current = world.say(world.frieda, "now")
    assert [m.content[0] for m in await context.gather_context(current, cfg.MAX_CONTEXT_MESSAGES)] == ["a", "b", "c"]


# -- reply_quote -----------------------------------------------------------------------------

async def test_reply_quote_is_only_the_message_replied_to(world):
    first = world.say(world.ana, "one")
    second = world.say(world.frieda, "two\nlines", reply_to=first)
    current = world.say(world.frieda, "now", reply_to=second)
    assert await context.reply_quote(current) == "Frieda: two\nlines"
    assert await context.reply_quote(first) == ""


async def test_reply_quote_uses_transcript_text_rules(world):
    own = world.bot_embed("Hi there")
    blank = world.say(world.ana, "")
    long = world.say(world.ana, "x" * 600)
    assert await context.reply_quote(world.say(world.frieda, "a", reply_to=own)) == f"{context.author_name(world.bot)}: Hi there"
    assert await context.reply_quote(world.say(world.frieda, "b", reply_to=blank)) == "Ana: …"
    assert await context.reply_quote(world.say(world.frieda, "c", reply_to=long)) == "Ana: " + "x" * 500


async def test_reply_quote_of_a_missing_message_is_empty(world):
    gone = world.say(world.ana, "gone")
    world.d.remove_message(gone)
    assert await context.reply_quote(world.say(world.frieda, "now", reply_to=gone)) == ""


async def test_reply_quote_in_another_channel(world):
    elsewhere = world.d.message(world.d.channels[3001], world.ana, "elsewhere")
    assert await context.reply_quote(world.say(world.frieda, "now", reply_to=elsewhere)) == "Ana: elsewhere"


async def test_reply_quote_to_an_unknown_channel_is_empty(world):
    elsewhere = world.d.message(world.d.channels[3001], world.ana, "elsewhere")
    reference = elsewhere.to_reference()
    reference.channel_id = 999999
    assert await context.reply_quote(world.say(world.frieda, "now", reference=reference)) == ""


async def test_reply_quote_takes_a_known_message_without_fetching(world):
    first = world.say(world.ana, "one")
    current = world.say(world.frieda, "now", reply_to=first)
    world.channel.raise_on["fetch_message"] = discord.HTTPException(type("R", (), {"status": 500, "reason": "x"})(), "boom")
    assert await context.reply_quote(current) == ""
    assert await context.reply_quote(current, [first]) == "Ana: one"


# -- author_name / channel_label --------------------------------------------------------------

def test_author_name_is_server_name_and_username(world):
    nicked = world.d.member(world.guild, world.d.users[201], nick="Half_Redacted")
    assert context.author_name(nicked) == f"Half_Redacted/{world.d.users[201].name}"
    assert context.author_name(world.ana) == world.ana.name  # no nickname: the username alone


def test_channel_label_names_a_thread_after_its_parent(world):
    assert context.channel_label(world.channel) == world.channel.name
    thread = world.d.channels[3100]
    assert context.channel_label(thread) == f"{thread.parent.name} › {thread.name}"


# -- gather_channel_history ------------------------------------------------------------------

async def test_channel_history_oldest_first_and_limited(world):
    for text in ["a", "b", "c"]:
        world.say(world.ana, text)
    assert names(await context.gather_channel_history(world.channel, 2)) == ["b", "c"]
    assert names(await context.gather_channel_history(world.channel, 10)) == ["a", "b", "c"]


async def test_channel_history_no_channel_or_nonpositive_limit(world):
    assert await context.gather_channel_history(None, 5) == []
    assert await context.gather_channel_history(world.channel, 0) == []
    assert await context.gather_channel_history(world.channel, -3) == []


async def test_channel_history_error_logs_and_gives_empty(world, caplog):
    world.channel.raise_on["history"] = discord.HTTPException(type("R", (), {"status": 500, "reason": "x"})(), "boom")
    with caplog.at_level("WARNING", logger="translate_bot"):
        assert await context.gather_channel_history(world.channel, 5) == []
    assert caplog.records[-1].getMessage().startswith("Couldn't fetch channel history for /ask: ")


async def test_channel_history_budget_is_half_with_a_floor_of_500_and_ignores_embeds(world):
    cfg.MAX_CONTEXT_TOKENS = 100  # 400 chars, half is 200, the floor is 500
    for _ in range(4):
        world.say(world.ana, "a" * 100)  # 108 each: 4 -> 432 fits in 500, 5 would not
    world.bot_embed("hidden")            # embed-only bot post counts as 0 text here
    texts = await context.gather_channel_history(world.channel, 10)
    assert len(texts) == 4 + 1
    cfg.MAX_CONTEXT_TOKENS = 1000        # 4000 chars, half is 2000
    for _ in range(25):
        world.say(world.ana, "a" * 100)
    assert len(await context.gather_channel_history(world.channel, 100)) == 2000 // 108
