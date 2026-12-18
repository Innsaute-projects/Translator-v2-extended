"""Task 40 (decisions.md 2026-12-18, setting descriptions): every setting has a one-line description, shown by /config
show, in the /config set refusal and in the autocomplete of the `key` option."""
import pytest

from translatebot.config import SETTINGS

DESCRIPTIONS = {
    "TARGET_LANGUAGE": "Language messages are translated into (a code like en, ja, zh-cn).",
    "BATCH_WINDOW_SECONDS": "Collects a channel's messages into one call until it's quiet this long.",
    "MAX_BATCH_AGE_SECONDS": "Sends a busy channel's batch anyway once it's this many seconds old.",
    "API_CALL_INTERVAL_SECONDS": "Minimum seconds between two model calls, across all API keys.",
    "ASK_DAILY_LIMIT": "How many /ask questions each person gets per day (resets 00:00 UTC).",
    "OUTPUT_MODE": "Post translations under each message, or all in one channel.",
    "TRANSLATIONS_CHANNEL_ID": "Where translations go when OUTPUT_MODE is dedicated_channel.",
    "MAX_CONTEXT_TOKENS": "Size limit for one model call (about 4 characters per token).",
    "DETECTION_TARGET_CONFIDENCE": "Sensitivity, 0-1: higher translates more messages, lower fewer.",
    "MIN_TEXT_LENGTH": "Shorter messages aren't auto-translated (Chinese/Japanese/Korean exempt).",
    "MAX_CONTEXT_MESSAGES": "Earlier messages sent along with each one to explain it (0 = none).",
    "TRANSLATION_NOTE_PERSONALITY": 'Tone of the explanation notes, e.g. "friendly". Empty = neutral.',
    "ENABLE_REASONING": "Let the model think before answering (slower, often better).",
    "REASONING_EFFORT": "How long the model thinks when reasoning is on: low, medium, high.",
    "LOG_CHANNEL_ID": "Channel for the bot's alerts (failed posts, API key problems).",
    "FORCE_TRANSLATE_EMOJI": "Reacting with this emoji translates a message. Empty = off.",
}
UNKNOWN = "❌ Unknown setting `{}`."


async def _run(fake_discord, action, user_id=205, **options):
    interaction = fake_discord.interaction(fake_discord.member_of(111, user_id), fake_discord.channels[3000])
    await fake_discord.command(f"config {action}", interaction, **options)
    return interaction.last


async def _autocomplete(fake_discord, action, current):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    return await fake_discord.autocomplete(f"config {action}", "key", interaction, current)


def test_every_setting_has_its_approved_description_and_fits_a_choice_name():
    assert {key: setting.description for key, setting in SETTINGS.items()} == DESCRIPTIONS
    for key, setting in SETTINGS.items():
        assert len(key) + 2 + len(setting.description) <= 100


async def test_show_one_setting_adds_the_description_line(flow_bot, fake_discord):
    reply = await _run(fake_discord, "show", key="OUTPUT_MODE")
    assert reply.content == "`OUTPUT_MODE`: `same_channel` · default\n-# " + DESCRIPTIONS["OUTPUT_MODE"]


async def test_show_all_adds_an_italic_line_to_every_field(flow_bot, fake_discord):
    reply = await _run(fake_discord, "show")
    for field in reply.embed.fields:
        assert field.value.endswith(f"\n*{DESCRIPTIONS[field.name]}*")


@pytest.mark.parametrize("action", ["show", "set", "reset"])
async def test_the_key_option_offers_every_setting_as_key_and_description(flow_bot, fake_discord, action):
    choices = await _autocomplete(fake_discord, action, "")
    assert [(c.name, c.value) for c in choices] == [(f"{key}: {text}", key) for key, text in DESCRIPTIONS.items()][:25]


async def test_autocomplete_filters_on_key_or_description_ignoring_case(flow_bot, fake_discord):
    by_key = await _autocomplete(fake_discord, "set", "min_text")
    assert [c.value for c in by_key] == ["MIN_TEXT_LENGTH"]
    by_text = await _autocomplete(fake_discord, "set", "SENSITIVITY")
    assert [c.value for c in by_text] == ["DETECTION_TARGET_CONFIDENCE"]
    assert await _autocomplete(fake_discord, "set", "no such setting") == []


@pytest.mark.parametrize("action, options", [("show", {}), ("set", {"value": "3"}), ("reset", {})])
async def test_a_typed_key_that_is_not_a_setting_is_refused_and_changes_nothing(flow_bot, fake_discord, action, options):
    reply = await _run(fake_discord, action, key="MIN_TEXT", **options)
    assert (reply.ephemeral, reply.content) == (True, UNKNOWN.format("MIN_TEXT"))
    assert flow_bot.guild_config.overrides(111) == {}


async def test_a_key_typed_in_lower_case_is_accepted(flow_bot, fake_discord):
    reply = await _run(fake_discord, "set", key=" min_text_length ", value="3")
    assert reply.content.startswith("✅ `MIN_TEXT_LENGTH` updated to `3`.")


@pytest.mark.parametrize("action, options", [("set", {"value": "3"}), ("reset", {})])
@pytest.mark.parametrize("key", ["MIN_TEXT", "MIN_TEXT_LENGTH", "ASK_DAILY_LIMIT"])
async def test_a_plain_member_always_gets_the_denial_never_an_unknown_key(flow_bot, fake_discord, action, options, key):
    denied = "Only the server owner, an administrator or the bot owner can view or change this server's settings."
    reply = await _run(fake_discord, action, user_id=206, key=key, **options)
    assert reply.content == denied
    assert flow_bot.guild_config.overrides(111) == {}


@pytest.mark.parametrize("action, options", [("show", {}), ("set", {"value": "3"}), ("reset", {})])
async def test_a_pasted_picker_entry_names_its_setting(flow_bot, fake_discord, action, options):
    entry = "MIN_TEXT_LENGTH: " + DESCRIPTIONS["MIN_TEXT_LENGTH"]
    reply = await _run(fake_discord, action, key=entry, **options)
    assert "MIN_TEXT_LENGTH" in reply.content and "Unknown setting" not in reply.content
    assert (await _run(fake_discord, "set", key="  min_text_length : whatever", value="4")).content.startswith("✅")
    assert flow_bot.settings_for(111).MIN_TEXT_LENGTH == 4
    assert (await _run(fake_discord, "set", key=": x", value="4")).content == UNKNOWN.format("")
