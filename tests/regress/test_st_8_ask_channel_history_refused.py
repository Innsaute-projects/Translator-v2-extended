"""BH-ST-8 / decision W6: /ask channel_history without Read Message History is refused and spends nothing."""
import discord


async def test_refusal_is_ephemeral_calls_no_model_and_costs_no_quota(flow_bot, fake_discord, fake_model):
    channel = fake_discord.channels[3000]
    fake_discord.message(channel, fake_discord.member_of(111, 206), "older talk")
    ana = fake_discord.member_of(111, 201)
    flow_bot.ask_config.allow(201)
    flow_bot.ask_config.set_access_enabled(True)
    used = flow_bot.ask_config.usage_count
    blind = discord.Permissions(view_channel=True, send_messages=True, read_message_history=False)
    interaction = await fake_discord.command("ask", fake_discord.interaction(ana, channel, permissions=blind), prompt="x", channel_history=3)
    assert interaction.last.content == "❌ You need Read Message History in this channel to use `channel_history`."
    assert interaction.last.ephemeral and not fake_model.requests and flow_bot.ask_config.usage_count == used
