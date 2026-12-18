"""BH-CM-18 (task 32 note; decisions.md W2-10): /config in a server showed the bot-wide LOG_CHANNEL_ID, a channel of
the bot owner's server, to that server's admins. It is shown as `(hidden)` to everyone but the bot owner."""
from translatebot.config import cfg

BETA = (222, 4000)
LOG_DESC = "\n-# Channel for the bot's alerts (failed posts, API key problems)."


async def _run(fake_discord, action, user_id, **options):
    guild_id, channel_id = BETA
    interaction = fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])
    await fake_discord.command(f"config {action}", interaction, **options)
    return interaction.last


async def test_an_admin_does_not_see_the_bot_wide_log_channel(flow_bot, fake_discord):
    cfg.LOG_CHANNEL_ID = 3000  # a channel of server 111
    show = await _run(fake_discord, "show", 205, key="LOG_CHANNEL_ID")
    assert show.content == "`LOG_CHANNEL_ID`: `(hidden)` · bot-wide" + LOG_DESC
    reset = await _run(fake_discord, "reset", 205, key="LOG_CHANNEL_ID")
    assert "3000" not in reset.content and "`(hidden)`" in reset.content


async def test_the_bot_owner_still_sees_it(flow_bot, fake_discord):
    cfg.LOG_CHANNEL_ID = 3000
    show = await _run(fake_discord, "show", 100, key="LOG_CHANNEL_ID")
    assert show.content == "`LOG_CHANNEL_ID`: `3000` · bot-wide" + LOG_DESC


async def test_a_servers_own_log_channel_is_shown(flow_bot, fake_discord):
    cfg.LOG_CHANNEL_ID = 3000
    await _run(fake_discord, "set", 205, key="LOG_CHANNEL_ID", value="4001")
    reset = await _run(fake_discord, "reset", 205, key="LOG_CHANNEL_ID")
    assert reset.content.startswith("✅ `LOG_CHANNEL_ID` is back to the bot-wide value `(hidden)`.")
    assert (await _run(fake_discord, "show", 205, key="LOG_CHANNEL_ID")).content == (
        "`LOG_CHANNEL_ID`: `(hidden)` · bot-wide" + LOG_DESC)
