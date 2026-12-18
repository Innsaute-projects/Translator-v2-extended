"""BH-CM-13: /apikey list splits into several messages when keys would exceed Discord's embed limits."""
from translatebot.api.keys import ApiKey


async def test_apikey_list_pages_stay_within_discord_limits(flow_bot, fake_discord):
    for n in range(22):  # 24 keys, each with a 200-character last error: under 25 fields but over 6,000 characters
        key = ApiKey(f"spare{n}", "http://127.0.0.1:9/chat/completions", "sk-abcd", "m", 0)
        key.last_error = "x" * 200
        flow_bot.keys.keys.append(key)
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    interaction = await fake_discord.command("apikey list", fake_discord.interaction(owner, channel), reraise=False)
    assert interaction.error is None, repr(interaction.error)
    names = [field.name.split(" — ")[0] for sent in interaction.sent for embed in sent.embeds for field in embed.fields]
    assert names == [key.name for key in flow_bot.keys.keys]
    assert len(interaction.sent) > 1
