"""BH-BT-21 (W2-9): an alert a server's own log channel can't take is written to the console log, with the server
id, and is not sent to any other channel."""
import logging

from fakes import forbidden
from translatebot.config import cfg


async def test_alert_the_servers_log_channel_refuses_goes_to_the_console(flow_bot, fake_discord, caplog):
    global_log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    own_log.raise_on["send"] = forbidden()
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        assert await flow_bot.notify_log_channel("⚠️ Something broke.", 222) is False
    assert global_log.sent == [] and own_log.sent == []
    [record] = [r for r in caplog.records if "Something broke" in r.getMessage()]
    assert record.levelno == logging.WARNING and "guild 222" in record.getMessage()
