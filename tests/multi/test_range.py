"""Task 29 (multi-server M2c): /translate range per-server queue cap (A4) and IGNORED_USER_IDS (D3), two guilds."""
import asyncio

from fakes.model import echo_translator

GERMAN = "Guten Morgen, wie geht es euch allen heute?"
FULL = "⏱️ This server already has 2 range translations queued. Try again in a minute."


def range_options(fake_discord, guild_id, channel_id, user_ids):
    channel = fake_discord.channels[channel_id]
    messages = [fake_discord.message(channel, fake_discord.member_of(guild_id, uid), f"{GERMAN} {uid}") for uid in user_ids]
    return channel, {"from_message": str(messages[0].id), "to_message": str(messages[-1].id)}


async def test_a_server_holds_two_range_slots_and_another_server_is_not_blocked(flow_bot, fake_discord, fake_model):
    gate = asyncio.Event()
    real = flow_bot.api.translate_batch

    async def held(*args, **kwargs):
        await gate.wait()
        return await real(*args, **kwargs)
    flow_bot.api.translate_batch = held
    fake_model.handler = echo_translator("EN: ")

    channel_a, options_a = range_options(fake_discord, 111, 3000, [201])
    channel_b, options_b = range_options(fake_discord, 222, 4000, [201])

    def interaction(guild, channel, user):
        return fake_discord.interaction(fake_discord.member_of(guild, user), channel)

    running = [asyncio.create_task(fake_discord.command("translate range", interaction(111, channel_a, uid), **options_a))
               for uid in (201, 202)]
    await fake_discord.until(lambda: flow_bot.range_queue_by_guild.get(111) == 2)

    refused = interaction(111, channel_a, 203)
    await fake_discord.command("translate range", refused, **options_a)
    assert [(s.kind, s.content, s.ephemeral) for s in refused.sent] == [("response", FULL, True)]
    assert 203 not in flow_bot.range_cooldowns  # a refusal charges nothing

    other = asyncio.create_task(fake_discord.command("translate range", interaction(222, channel_b, 203), **options_b))
    await fake_discord.until(lambda: flow_bot.range_queue_by_guild.get(222) == 1)
    assert flow_bot.range_queue_by_guild == {111: 2, 222: 1} and flow_bot.range_queue_size == 3

    gate.set()
    flow_bot.api.translate_batch = real
    await asyncio.gather(*running, other)
    assert flow_bot.range_queue_by_guild == {} and flow_bot.range_queue_size == 0


async def test_the_server_slot_is_given_back_when_the_range_fails(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    await fake_discord.command("translate range", interaction, from_message="nope", to_message="5")
    assert flow_bot.range_queue_by_guild == {} and flow_bot.range_queue_size == 0


async def test_range_skips_ignored_users_in_their_own_server_only(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("IGNORED_USER_IDS", {201})
    fake_model.handler = echo_translator("EN: ")
    channel, options = range_options(fake_discord, 111, 3000, [201, 205])
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), channel)
    await fake_discord.command("translate range", interaction, **options)
    assert interaction.last.embed.description == f"**Ana:** *(I don't translate this user)*\n**Mod:** EN: {GERMAN} 205"
    # decisions.md P7: never translated, but kept in the transcript as context marked "ignored"
    assert fake_model.requests[0].transcripts == [[
        {"author": fake_discord.member_of(111, 201).name, "text": f"{GERMAN} 201", "ignored": True},
        {"id": 0, "author": "Mod", "text": f"{GERMAN} 205", "requested": True}]]
