"""CL-BT-5 (decisions.md:20): a failing post path alerts the log channel at most once per channel per 10 minutes."""
import logging

from fakes import forbidden
from translatebot.config import POST_FAILURE_ALERT_INTERVAL
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
FORBIDDEN_3001 = "⚠️ Missing permission to send messages in <#3001>."


def _log_channel(fake_discord):
    channel = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    return channel


def _translate_everything(fake_model):
    def handle(request):
        if isinstance(request.payload, dict) and "messages" in request.payload:
            return {"translations": [{"id": m["id"], "translation": "EN", "source_language": "de"}
                                     for m in request.payload["messages"]]}
        return {"translation": "EN", "source_language": "de"}
    fake_model.handler = handle


def test_interval_is_ten_minutes():
    assert POST_FAILURE_ALERT_INTERVAL == 600.0


async def test_forbidden_alerts_once_per_channel_per_interval(flow_bot, fake_discord, fake_model, caplog):
    log = _log_channel(fake_discord)
    _translate_everything(fake_model)
    a, b = fake_discord.channels[3001], fake_discord.channels[3100]  # thread 3100: auto-on via guild 111
    a.raise_on["send"] = b.raise_on["send"] = forbidden()
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        for text in (GERMAN, GERMAN_2):
            await fake_discord.say(a, fake_discord.member_of(111, 206), text)
            await fake_discord.settle()
        await fake_discord.say(b, fake_discord.member_of(111, 206), GERMAN)
        await fake_discord.settle()
    assert [s.embed.description for s in log.sent] == [
        FORBIDDEN_3001, "⚠️ Missing permission to send messages in <#3100>."]
    assert caplog.messages.count("Missing permission to send messages in 3001") == 2  # still logged every time

    flow_bot._post_failure_alerts[3001] -= POST_FAILURE_ALERT_INTERVAL  # as if ten minutes had passed
    await fake_discord.say(a, fake_discord.member_of(111, 205), GERMAN)
    await fake_discord.settle()
    assert [s.embed.description for s in log.sent] == [
        FORBIDDEN_3001, "⚠️ Missing permission to send messages in <#3100>.", FORBIDDEN_3001]


async def test_alert_just_inside_the_interval_is_suppressed(flow_bot, fake_discord):
    log = _log_channel(fake_discord)
    await flow_bot._alert_post_failure(3001, "first")
    flow_bot._post_failure_alerts[3001] -= POST_FAILURE_ALERT_INTERVAL - 5
    await flow_bot._alert_post_failure(3001, "second")
    assert [s.embed.description for s in log.sent] == ["first"]


async def test_unsent_alert_does_not_use_up_the_window(flow_bot, fake_discord, fake_model):
    """No log channel yet: the failure is not alerted, and once LOG_CHANNEL_ID is set the next one alerts at once."""
    _translate_everything(fake_model)
    channel = fake_discord.channels[3001]
    channel.raise_on["send"] = forbidden()
    await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()
    assert 3001 not in flow_bot._post_failure_alerts

    log = _log_channel(fake_discord)  # the operator sets LOG_CHANNEL_ID via /config
    await fake_discord.say(channel, fake_discord.member_of(111, 205), GERMAN_2)
    await fake_discord.settle()
    assert [s.embed.description for s in log.sent] == [FORBIDDEN_3001]


async def test_alert_whose_send_fails_does_not_use_up_the_window(flow_bot, fake_discord):
    from fakes import http_error
    log = _log_channel(fake_discord)
    log.raise_on["send"] = http_error(500)
    await flow_bot._alert_post_failure(3001, "lost")
    assert 3001 not in flow_bot._post_failure_alerts
    del log.raise_on["send"]
    await flow_bot._alert_post_failure(3001, "sent")
    assert [s.embed.description for s in log.sent] == ["sent"]
    assert 3001 in flow_bot._post_failure_alerts


async def test_notify_log_channel_reports_whether_it_sent(flow_bot, fake_discord):
    from fakes import http_error
    assert await flow_bot.notify_log_channel("no channel set") is False
    log = _log_channel(fake_discord)
    assert await flow_bot.notify_log_channel("ok") is True
    log.raise_on["send"] = http_error(500)
    assert await flow_bot.notify_log_channel("refused") is False


async def test_missing_dedicated_channel_alerts_once(flow_bot, fake_discord, fake_model, caplog):
    log = _log_channel(fake_discord)
    flow_bot.guild_config.set(222, "OUTPUT_MODE", "dedicated_channel")  # server keys (contract v2, 3.3)
    flow_bot.guild_config.set(222, "TRANSLATIONS_CHANNEL_ID", "123")
    _translate_everything(fake_model)
    channel = fake_discord.channels[4001]
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        for text, reactor in ((GERMAN, 205), (GERMAN_2, 201)):  # two members: one cooldown each (D4)
            message = fake_discord.message(channel, fake_discord.member_of(222, 206), text)
            await fake_discord.react(message, fake_discord.member_of(222, reactor))
    assert [s.embed.description for s in log.sent] == [
        "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's fixed."]
    assert caplog.messages.count("Dedicated translations channel 123 of guild 222 not found") == 2


async def test_other_log_channel_alerts_are_not_limited(flow_bot, fake_discord):
    log = _log_channel(fake_discord)
    await flow_bot._fail_all([], "⚠️ one")
    await flow_bot._fail_all([], "⚠️ one")
    await flow_bot.notify_log_channel("x")
    await flow_bot.notify_log_channel("x")
    assert [s.embed.description for s in log.sent] == ["⚠️ one", "⚠️ one", "x", "x"]
