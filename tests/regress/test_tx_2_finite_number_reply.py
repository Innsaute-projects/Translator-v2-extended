"""BH-TX-2: /config refuses nan and inf through the usual invalid-value reply and writes nothing."""
from translatebot import config


async def test_config_nan_reply_text(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])
    await fake_discord.command("config", interaction, key="API_CALL_INTERVAL_SECONDS", value="inf")
    assert interaction.last.text == "❌ Invalid value for `API_CALL_INTERVAL_SECONDS`: must be a finite number"
    assert "API_CALL_INTERVAL_SECONDS" not in config.ENV_FILE.read_text()
