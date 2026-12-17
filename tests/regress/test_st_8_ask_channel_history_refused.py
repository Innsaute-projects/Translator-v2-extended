"""BH-ST-8 / decision W6: /ask channel_history without Read Message History is refused and spends nothing."""
import discord


async def test_refusal_is_ephemeral_calls_no_model_and_costs_no_quota(flow_bot, fake_discord, fake_model):
    channel = fake_discord.channels[3000]
    fake_discord.message(channel, fake_discord.member_of(111, 206), "older talk")
    ana = fake_discord.member_of(111, 201)
    flow_bot.ask_config.allow(201)
    flow_bot.ask_config.set_access_enabled(True)
    used = dict(flow_bot.ask_config.usage_counts)
    blind = discord.Permissions(view_channel=True, send_messages=True, read_message_history=False)
    interaction = await fake_discord.command("ask", fake_discord.interaction(ana, channel, permissions=blind), prompt="x", channel_history=3)
    assert interaction.last.content == "❌ You need Read Message History in this channel to use `channel_history`."
    assert interaction.last.ephemeral and not fake_model.requests and flow_bot.ask_config.usage_counts == used


async def test_a_dm_is_not_refused(flow_bot, fake_discord, fake_model):
    """In a DM `interaction.permissions` is empty, but the asker is a party to the DM and can read it."""
    flow_bot.ask_config.allow(201)
    flow_bot.ask_config.set_access_enabled(True)
    fake_model.reply("ok")
    interaction = await fake_discord.command("ask", fake_discord.interaction(fake_discord.users[201], None), prompt="x", channel_history=3)
    assert len(fake_model.requests) == 1
    assert interaction.last.content != "❌ You need Read Message History in this channel to use `channel_history`."
