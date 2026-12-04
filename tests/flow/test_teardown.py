"""The harness leaves nothing running after a test, and settle() watches the bot, not the fake server (task 4)."""
import asyncio

import aiohttp
import pytest

from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."


def _new_tasks(before):
    return [t for t in asyncio.all_tasks() if t not in before and not t.done()]


async def test_stop_cancels_open_batch_windows(make_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS, cfg.API_CALL_INTERVAL_SECONDS = 5.0, 0.0
    bot = make_bot()
    fake_discord.attach(bot, model=fake_model)
    fake_model.attach(bot, interval=0.0)
    before = set(asyncio.all_tasks())
    await fake_discord.start()
    started = set(asyncio.all_tasks())
    await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)
    assert _new_tasks(started)  # the open batch window is pending

    await fake_discord.stop()

    assert _new_tasks(before) == [] and fake_model.requests == [] and bot.is_closed()


async def test_stop_cancels_a_call_in_flight(make_bot, fake_discord, fake_model):
    cfg.BATCH_WINDOW_SECONDS, cfg.API_CALL_INTERVAL_SECONDS = 0.01, 0.0
    fake_model.translations("Good morning", delay=2.0)
    bot = make_bot()
    fake_discord.attach(bot, model=fake_model)
    fake_model.attach(bot, interval=0.0)
    before = set(asyncio.all_tasks())
    await fake_discord.start()
    await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: fake_model.in_flight, what="the model call to start")

    await fake_discord.stop()

    assert _new_tasks(before) == [] and fake_discord.channels[3001].sent == []


@pytest.mark.filterwarnings("error::RuntimeWarning", "error::pytest.PytestUnraisableExceptionWarning")
async def test_a_test_may_end_while_a_batch_window_is_open(flow_bot, fake_discord):
    cfg.BATCH_WINDOW_SECONDS = 0.05  # would flush during teardown (an unscripted request) unless stop() cancels it
    await fake_discord.say(fake_discord.channels[3001], fake_discord.member_of(111, 206), GERMAN)


async def test_settle_ignores_the_model_servers_keep_alive_connections(fake_discord, fake_model):
    fake_discord.model = fake_model
    fake_model.reply("hi")
    async with aiohttp.ClientSession() as session:  # one open session: the server keeps its connection task alive
        async with session.post(fake_model.endpoint, json={"messages": []}) as response:
            assert response.status == 200
        await fake_discord.settle(timeout=1.0)
    assert fake_model.in_flight == 0
