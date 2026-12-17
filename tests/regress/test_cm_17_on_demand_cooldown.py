"""BH-CM-17 / BH-BT-9 (D4): /translate text and message share one 5 s per-user cooldown; BH-BT-13 (D3): /translate
message refuses messages of IGNORED_USER_IDS."""
import types

from fakes.model import echo_translator
from translatebot.commands import translate

GERMAN = "Guten Morgen, wie geht es euch allen heute?"


def ask(fake_discord, user=206):
    return fake_discord.interaction(fake_discord.member_of(111, user), fake_discord.channels[3000])


async def test_a_second_translate_inside_five_seconds_replies_the_wait(flow_bot, fake_discord, fake_model, monkeypatch):
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr("translatebot.bot.core.time", types.SimpleNamespace(monotonic=lambda: clock.now))
    fake_model.handler = echo_translator("EN: ")
    await fake_discord.command("translate text", ask(fake_discord), text=GERMAN)
    message = fake_discord.message(fake_discord.channels[3000], fake_discord.member_of(111, 205), GERMAN)

    clock.now = 1003.2
    second = ask(fake_discord)
    await fake_discord.command("translate message", second, message=str(message.id))  # another command, same cooldown
    assert [(s.kind, s.content, s.ephemeral) for s in second.sent] == [
        ("response", "⏱️ Please wait 2s before using this command again.", True)]
    assert len(fake_model.requests) == 1

    clock.now = 1004.9
    third = ask(fake_discord)
    await fake_discord.command("translate text", third, text=GERMAN)
    assert third.last.content == "⏱️ Please wait 1s before using this command again."  # never 0s

    clock.now = 1005.0
    fourth = ask(fake_discord)
    await fake_discord.command("translate text", fourth, text=GERMAN)
    assert fourth.last.embed is not None and len(fake_model.requests) == 2


async def test_the_cooldown_is_per_user(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    await fake_discord.command("translate text", ask(fake_discord, 206), text=GERMAN)
    other = ask(fake_discord, 201)
    await fake_discord.command("translate text", other, text=GERMAN)
    assert other.last.embed is not None and len(fake_model.requests) == 2


async def test_a_call_that_reaches_no_model_does_not_start_the_cooldown(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    bad = ask(fake_discord)
    await fake_discord.command("translate message", bad, message="https://discord.com/channels/111/3000/1")
    assert bad.last.content.startswith("❌")
    assert 206 not in flow_bot.on_demand_cooldowns
    good = ask(fake_discord)
    await fake_discord.command("translate text", good, text=GERMAN)
    assert good.last.embed is not None


async def test_translate_message_refuses_a_message_of_an_ignored_user(flow_bot, fake_discord, fake_model, set_constant):
    set_constant("IGNORED_USER_IDS", {201})
    message = fake_discord.message(fake_discord.channels[3000], fake_discord.member_of(111, 201), GERMAN)
    interaction = ask(fake_discord)
    await fake_discord.command("translate message", interaction, message=str(message.id))
    assert interaction.last.content == "❌ I don't translate messages from this user."
    assert fake_model.requests == [] and 206 not in flow_bot.on_demand_cooldowns


async def test_a_refund_leaves_a_newer_stamp_from_another_path(flow_bot, fake_discord, fake_model, monkeypatch):
    interaction = ask(fake_discord)
    real_fetch = translate._fetch_linked_message

    async def fetch_while_another_path_stamps(*args, **kwargs):
        flow_bot.on_demand_cooldowns[206] = 5000.0  # e.g. the Translate menu claimed it meanwhile
        return await real_fetch(*args, **kwargs)
    monkeypatch.setattr("translatebot.commands.translate._fetch_linked_message", fetch_while_another_path_stamps)
    await fake_discord.command("translate message", interaction, message="https://discord.com/channels/111/3000/1")
    assert interaction.last.content.startswith("❌")  # no model call, so the claim is refunded...
    assert flow_bot.on_demand_cooldowns[206] == 5000.0  # ...but the newer stamp stays
