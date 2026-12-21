"""W4-D4 (task 46): /askusage tells the bot owner how much /ask has been used, in total and per user, DMs included."""
import datetime
import json

import discord
import pytest

from translatebot.stores.usage import AskConfigStore


@pytest.fixture
def clock(monkeypatch):
    holder = {"now": datetime.datetime(2026, 12, 21, 12, 0, tzinfo=datetime.timezone.utc)}
    monkeypatch.setattr(discord.utils, "utcnow", lambda: holder["now"])
    return holder


async def run(fake_discord, name, user_id, **options):
    """`name` by `user_id` in a DM."""
    return (await fake_discord.command(name, fake_discord.interaction(fake_discord.users[user_id], None), **options)).last


async def test_only_the_owner_may_see_it(flow_bot, fake_discord):
    reply = await run(fake_discord, "askusage", 201)
    assert (reply.content, reply.ephemeral) == ("Only the bot owner can see /ask usage.", True)


async def test_total_and_per_user_counts(flow_bot, fake_discord, fake_model, clock):
    for user_id in (201, 201, 201, 201, 100):  # 201 is allowed; the owner's 3 calls of 2026-12-01 are in the fixture
        fake_model.reply("answer")
        await run(fake_discord, "ask", user_id, prompt="hi")
    fake_model.reply(status=500, times=2)
    await run(fake_discord, "ask", 201, prompt="this one fails and is not counted")
    reply = await run(fake_discord, "askusage", 100)
    assert reply.ephemeral
    assert reply.content == ("**`/ask` usage**: 8 in total since 2026-12-01, 5 today (UTC)\n"
                             "• <@100>: 4 (1 today)\n• <@201>: 4 (4 today)")
    clock["now"] += datetime.timedelta(days=1)
    reply = await run(fake_discord, "askusage", 100)
    assert reply.content.splitlines()[0] == "**`/ask` usage**: 8 in total since 2026-12-01, 0 today (UTC)"


async def test_nothing_used_yet(flow_bot, fake_discord):
    flow_bot.ask_config.total_counts.clear()
    assert (await run(fake_discord, "askusage", 100)).content == "`/ask` hasn't been used yet."


async def test_a_long_list_fits_in_one_message(flow_bot, fake_discord):
    first = 1234567890123456789
    flow_bot.ask_config.total_counts = {first + n: 100_000 - n for n in range(40)}
    content = (await run(fake_discord, "askusage", 100)).content
    assert len(content) < 2000 and content.endswith("\n• … and 15 more") and content.count("<@") == 25


def test_totals_survive_a_removal_a_new_day_and_a_restart(data_dir, clock):
    store = AskConfigStore()
    store.use_daily_quota(201, 5)
    day = store.usage_day
    clock["now"] += datetime.timedelta(days=1)
    store.use_daily_quota(201, 5)
    store.disallow(201)
    assert AskConfigStore().total_counts == {100: 3, 201: 2}
    store.give_back_daily_quota(201, day)  # a call of the day before failed after midnight
    assert (store.total_counts, store.usage_counts) == ({100: 3, 201: 1}, {201: 1})
    assert AskConfigStore().total_counts == {100: 3, 201: 1}


def test_a_first_call_stamps_the_start(data_dir, clock):
    (data_dir / "ask_config.json").write_text("{}", encoding="utf-8")
    store = AskConfigStore()
    store.use_daily_quota(100, 0)
    assert (store.total_counts, store.total_since) == ({100: 1}, "2026-12-21")
    assert json.loads((data_dir / "ask_config.json").read_text(encoding="utf-8"))["total_since"] == "2026-12-21"
