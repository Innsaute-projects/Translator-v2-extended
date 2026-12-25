"""W4-D3 (task 46): /stats also shows today's API calls (UTC) and the auto-translations the model found nothing to translate in."""
import datetime
import json

import discord
import pytest

from translatebot.config import cfg
from translatebot.stores.usage import StatsStore

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."


@pytest.fixture
def clock(monkeypatch):
    holder = {"now": datetime.datetime(2026, 12, 21, 23, 50, tzinfo=datetime.timezone.utc)}
    monkeypatch.setattr(discord.utils, "utcnow", lambda: holder["now"])
    return holder


def test_todays_calls_start_again_at_midnight_utc(data_dir, clock):
    store = StatsStore()
    store.record_api_call(111)
    store.record_api_call(111)
    assert (store.get(111)["api_calls"], store.get(111)["api_calls_today"]) == (6, 2)
    clock["now"] += datetime.timedelta(minutes=20)
    assert (store.get(111)["api_calls"], store.get(111)["api_calls_today"]) == (6, 0)  # reading is enough
    store.record_api_call(111)
    assert (store.get(111)["api_calls"], store.get(111)["api_calls_today"]) == (7, 1)
    store.save_if_dirty()
    assert StatsStore().get(111) == store.get(111)  # a restart keeps the day's count


def test_bad_new_counters_are_dropped_and_the_rest_kept(data_dir):
    (data_dir / "stats.json").write_text(json.dumps(
        {"111": {"total": 3, "api_calls_today": "2", "api_calls_day": 5, "not_needed": None}}), encoding="utf-8")
    store = StatsStore()
    assert store.guilds == {111: {"total": 3}}
    assert (store.get(111)["api_calls_today"], store.get(111)["not_needed"]) == (0, 0)


async def _shown(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    await fake_discord.command("stats", interaction)
    return {field.name: field.value for field in interaction.last.embed.fields}


async def test_an_auto_translation_the_model_skips_is_counted(flow_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS = 0.05
    fake_model.translations("SKIP", source="en")
    await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()
    shown = await _shown(fake_discord)
    assert (shown["API calls"], shown["Nothing to translate"], shown["Total translated"]) == ("5\n1 today", "1", "12")


async def test_a_requested_translation_that_is_skipped_is_not(flow_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS = 0.05
    fake_model.translations("SKIP", source="en")
    channel = fake_discord.channels[3002]  # auto-translation is off here
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    asked = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", asked, message)
    await fake_discord.until(lambda: asked.replies)
    assert asked.last.content == "Nothing to translate: it's already in `en`, or has no words to translate."
    assert (await _shown(fake_discord))["Nothing to translate"] == "0"
