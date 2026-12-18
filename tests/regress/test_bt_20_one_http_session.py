"""BH-BT-20: the API client opens one HTTP session for all its calls and closes it when the bot closes."""
import aiohttp

from fakes.model import echo_translator

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."


async def test_calls_share_one_session_closed_with_the_bot(flow_bot, fake_discord, fake_model, monkeypatch):
    sessions = []
    real = aiohttp.ClientSession

    def counting(*args, **kwargs):
        sessions.append(real(*args, **kwargs))
        return sessions[-1]
    monkeypatch.setattr(aiohttp, "ClientSession", counting)
    fake_model.handler = echo_translator("EN: ")
    channel = fake_discord.channels[3002]
    for user_id, text in ((201, GERMAN), (202, GERMAN_2)):
        message = fake_discord.message(channel, fake_discord.member_of(111, 206), text)
        await fake_discord.react(message, fake_discord.member_of(111, user_id))
    assert len(fake_model.requests) == 2 and len(sessions) == 1
    await flow_bot.close()
    assert sessions[0].closed
