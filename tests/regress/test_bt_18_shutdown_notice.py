"""BH-BT-18 (decisions.md W3-7): at shutdown everyone still waiting for a translation (in flight or in an open batch)
is told, privately, that the bot is restarting."""
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
RESTARTING = "⚠️ The bot is restarting; try again in a minute."


async def test_waiting_requesters_are_told_at_shutdown(flow_bot, fake_discord, fake_model):
    fake_model.translations("Good morning", source="de", delay=5.0)
    channel = fake_discord.channels[3002]
    author = fake_discord.member_of(111, 206)
    in_flight = fake_discord.interaction(fake_discord.member_of(111, 201), channel)
    await fake_discord.context_menu("Translate", in_flight, fake_discord.message(channel, author, GERMAN))
    await fake_discord.until(lambda: fake_model.requests, what="the model call to start")
    cfg.BATCH_WINDOW_SECONDS = 30.0
    batched = fake_discord.interaction(fake_discord.member_of(111, 202), channel)
    await fake_discord.context_menu("Translate", batched, fake_discord.message(channel, author, GERMAN_2))
    await flow_bot.close()
    for interaction in (in_flight, batched):
        assert (interaction.last.content, interaction.last.ephemeral) == (RESTARTING, True)
    assert channel.sent == [] and len(fake_model.requests) == 1
