"""Pins for translatebot/bot/embeds.py and translatebot/bot/batching.py (task 8)."""
import discord

from fakes import http_error
from translatebot.bot.batching import PendingMessage, TranslationBatch
from translatebot.bot.embeds import _followup, translation_embed
from translatebot.cache import TranslationResult


def test_embed_for_a_message(fake_discord):
    channel = fake_discord.channels[3001]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), "Hallo")
    result = TranslationResult("Hello", source_language="de", note="n" * 2000, answer="")
    embed = translation_embed(result, "o" * 1100, "en", message, badge="✏️ ", footer="f")
    data = embed.to_dict()
    assert data["description"] == "Hello" and data["color"] == discord.Color.blurple().value
    assert embed.timestamp == message.created_at
    assert data["author"] == {"name": "✏️ Frieda  (de → en)", "icon_url": message.author.display_avatar.url}
    assert [(f["name"], len(f["value"]), f["inline"]) for f in data["fields"]] == [
        ("Original", 1024, False), ("Note", 1024, False), ("Source", len(f"[Jump to message]({message.jump_url})"), False)]
    assert data["fields"][0]["value"].endswith("...") and data["footer"] == {"text": "f"}


def test_embed_without_message():
    result = TranslationResult("t" * 5000, source_language="ja", answer="It means hi")
    data = translation_embed(result, "こんにちは", "fr").to_dict()
    assert data["author"] == {"name": "Translate  (ja → fr)"}
    assert len(data["description"]) == 4096 and "timestamp" not in data and "footer" not in data
    assert [(f["name"], f["value"]) for f in data["fields"]] == [("Original", "こんにちは"), ("Answer", "It means hi")]


async def test_followup_sends_ephemeral_and_reports_failure(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    await interaction.response.defer(ephemeral=True)
    assert await _followup(interaction, content="hi") is True
    assert (interaction.last.content, interaction.last.extra["requested_ephemeral"]) == ("hi", True)
    interaction.raise_on["followup.send"] = http_error(500)
    assert await _followup(interaction, content="lost") is False


def test_posts_publicly():
    assert PendingMessage(None).posts_publicly
    assert not PendingMessage(None, forced=True).posts_publicly
    assert PendingMessage(None, forced=True, public=True).posts_publicly


def test_absorb_merges_flags_interactions_and_updates():
    first = PendingMessage("m1", "de", forced=True, interactions=["i1"], requested_by="Ana")
    second = PendingMessage("m2", "fr", forced=False, public=True, interactions=["i2"], requested_by="Ben")
    first.absorb(second)
    assert (first.message, first.detected_language, first.forced, first.public, first.updated) == ("m1", "de", False, True, False)
    assert first.interactions == ["i1", "i2"] and first.requested_by == "Ana"
    first.absorb(PendingMessage("m3", "es", forced=True, updated=True))
    assert (first.message, first.detected_language, first.updated, first.forced) == ("m3", "es", True, False)


def test_batch_defaults():
    batch = TranslationBatch()
    assert batch.messages == [] and batch.task is None and batch.opened_at > 0
    assert TranslationBatch().messages is not batch.messages
