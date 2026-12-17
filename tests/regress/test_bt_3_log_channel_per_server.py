"""BH-BT-3 (contract v2, 3.5): an alert about a server goes to that server's own log channel (its LOG_CHANNEL_ID
override, if it is one of its channels), else to the global one; bot-wide alerts go only to the global one."""
from fakes import forbidden
from fakes.model import echo_translator
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."


def _logs(fake_discord, flow_bot):
    global_log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    return global_log, own_log


def _texts(channel):
    return [post.embed.description for post in channel.sent]


async def test_post_failures_alert_their_own_server(flow_bot, fake_discord, fake_model):
    global_log, own_log = _logs(fake_discord, flow_bot)
    fake_model.handler = echo_translator("EN: ")
    for channel_id, guild_id in ((4001, 222), (3001, 111)):
        fake_discord.channels[channel_id].raise_on["send"] = forbidden()
        await fake_discord.say(fake_discord.channels[channel_id], fake_discord.member_of(guild_id, 206), GERMAN)
        await fake_discord.settle()
    assert _texts(own_log) == ["⚠️ Missing permission to send messages in <#4001>."]
    assert _texts(global_log) == ["⚠️ Missing permission to send messages in <#3001>."]


async def test_a_failed_call_alerts_the_server_of_its_pack(flow_bot, fake_discord, monkeypatch):
    global_log, own_log = _logs(fake_discord, flow_bot)

    async def boom(*args, **kwargs):
        raise RuntimeError("boom")
    monkeypatch.setattr(flow_bot.api, "translate_batch", boom)
    await fake_discord.say(fake_discord.channels[4001], fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.settle()
    assert _texts(own_log) == ["⚠️ A translation call failed: RuntimeError: boom"] and global_log.sent == []


async def test_a_log_channel_outside_its_server_and_bot_wide_alerts_use_the_global_one(flow_bot, fake_discord):
    global_log, own_log = _logs(fake_discord, flow_bot)
    flow_bot.guild_config.set(111, "LOG_CHANNEL_ID", "4900")  # a channel of 222
    await flow_bot.notify_log_channel("about 111", 111)
    await flow_bot.notify_log_channel("API key alert")
    await flow_bot.notify_log_channel("about 222", 222)
    assert _texts(global_log) == ["about 111", "API key alert"] and _texts(own_log) == ["about 222"]
