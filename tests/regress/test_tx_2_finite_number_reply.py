"""BH-TX-2: /config refuses nan and inf through the usual invalid-value reply and writes nothing."""
from translatebot import config


async def test_config_nan_reply_text(flow_bot, fake_discord):
    # API_CALL_INTERVAL_SECONDS is bot-wide (task 28), so the bot owner (100) changes it.
    interaction = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    await fake_discord.command("config set", interaction, key="API_CALL_INTERVAL_SECONDS", value="inf")
    assert interaction.last.text == ("❌ Invalid value for `API_CALL_INTERVAL_SECONDS`: must be a finite number\n"
                                     "-# Minimum seconds between two model calls, across all API keys.")
    assert "API_CALL_INTERVAL_SECONDS" not in config.ENV_FILE.read_text()
