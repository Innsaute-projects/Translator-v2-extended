"""/config set ENABLE_REASONING with the strict flag parser (CL-TX-3, approved in decisions.md:20). The setting is
bot-wide (task 28), so the bot owner changes it."""
from translatebot import config
from translatebot.config import cfg


async def _config(flow_bot, fake_discord, value):
    owner = fake_discord.member_of(111, 100)
    interaction = fake_discord.interaction(owner, fake_discord.channels[3000])
    await fake_discord.command("config set", interaction, key="ENABLE_REASONING", value=value)
    return interaction.last.text


async def test_config_rejects_a_typo_and_a_blank_and_keeps_the_value(flow_bot, fake_discord):
    for bad in ("ture", ""):
        text = await _config(flow_bot, fake_discord, bad)
        assert text == ("❌ Invalid value for `ENABLE_REASONING`: must be 'true' or 'false'\n"
                        "-# Let the model think before answering (slower, often better).")
        assert cfg.ENABLE_REASONING is True
    assert "ENABLE_REASONING" not in config.ENV_FILE.read_text()


async def test_config_accepts_off_and_persists_it(flow_bot, fake_discord):
    text = await _config(flow_bot, fake_discord, "off")
    assert text.startswith("✅ `ENABLE_REASONING` updated to `False`.")
    assert cfg.ENABLE_REASONING is False
    assert "ENABLE_REASONING" in config.ENV_FILE.read_text()
