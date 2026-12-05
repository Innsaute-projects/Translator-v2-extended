"""/config ENABLE_REASONING with the strict flag parser (CL-TX-3, approved in decisions.md:20)."""
from translatebot import config
from translatebot.config import cfg


async def _config(flow_bot, fake_discord, value):
    admin = fake_discord.member_of(111, 205)
    interaction = fake_discord.interaction(admin, fake_discord.channels[3000])
    await fake_discord.command("config", interaction, key="ENABLE_REASONING", value=value)
    return interaction.last.text


async def test_config_rejects_a_typo_and_a_blank_and_keeps_the_value(flow_bot, fake_discord):
    for bad in ("ture", ""):
        text = await _config(flow_bot, fake_discord, bad)
        assert text == "❌ Invalid value for `ENABLE_REASONING`: must be 'true' or 'false'"
        assert cfg.ENABLE_REASONING is True
    assert "ENABLE_REASONING" not in config.ENV_FILE.read_text()


async def test_config_accepts_off_and_persists_it(flow_bot, fake_discord):
    text = await _config(flow_bot, fake_discord, "off")
    assert text.startswith("✅ `ENABLE_REASONING` updated to `False`.")
    assert cfg.ENABLE_REASONING is False
    assert "ENABLE_REASONING" in config.ENV_FILE.read_text()
