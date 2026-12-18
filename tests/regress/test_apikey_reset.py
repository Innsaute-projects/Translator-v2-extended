"""/apikey reset (decisions.md 2026-12-18 reset line): a cooling-down or disabled key is usable again at once; its
counters stay; only the bot owner may use it."""
import time


async def _reset(fake_discord, user_id, name):
    interaction = fake_discord.interaction(fake_discord.member_of(111, user_id), fake_discord.channels[3000])
    await fake_discord.command("apikey reset", interaction, name=name)
    return interaction.last


async def test_a_disabled_and_cooling_key_is_ready_again(flow_bot, fake_discord):
    key = flow_bot.keys.keys[0]
    key.disabled_reason, key.cooldown_until, key.strikes, key.alerted = "HTTP 401", time.monotonic() + 600, 3, True
    key.calls, key.failures, key.last_error = 7, 4, "HTTP 401"
    reply = await _reset(fake_discord, 100, key.name)
    assert (reply.content, reply.ephemeral) == (f"✅ API key `{key.name}` is ready again.", True)
    assert key.status() == "ready" and key.strikes == 0 and not key.alerted
    assert (key.calls, key.failures, key.last_error) == (7, 4, "HTTP 401")


async def test_unknown_key(flow_bot, fake_discord):
    assert (await _reset(fake_discord, 100, "nope")).content == "There's no key named `nope`."


async def test_only_the_bot_owner(flow_bot, fake_discord):
    key = flow_bot.keys.keys[0]
    key.disabled_reason = "HTTP 401"
    await _reset(fake_discord, 205, key.name)  # an administrator, not the bot owner
    assert key.disabled_reason == "HTTP 401"


async def test_a_waiting_request_picks_the_key_up(flow_bot, fake_discord):
    import asyncio
    for key in flow_bot.keys.keys:
        key.cooldown_until = time.monotonic() + 25  # under MAX_COOLDOWN_WAIT, so acquire() waits instead of giving up
    waiter = asyncio.create_task(flow_bot.api.acquire())
    await asyncio.sleep(0)
    await _reset(fake_discord, 100, flow_bot.keys.keys[0].name)
    key = await asyncio.wait_for(waiter, timeout=2)
    assert key is flow_bot.keys.keys[0]
    await flow_bot.api.release(key, used=False)
