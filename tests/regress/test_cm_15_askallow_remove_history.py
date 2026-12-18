"""BH-CM-15: /askallow remove drops the user's conversation, but only when they were actually removed."""


async def test_remove_of_a_user_not_on_the_list_keeps_their_history(flow_bot, fake_discord):
    flow_bot.ask_history[206] = [("q", "a")]
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    interaction = await fake_discord.command("askallow", fake_discord.interaction(owner, channel),
                                             user=fake_discord.users[206], remove=True)
    assert "wasn't on the `/ask` allow-list" in interaction.last.content
    assert 206 in flow_bot.ask_history


async def test_remove_of_an_allowed_user_drops_their_history(flow_bot, fake_discord):
    flow_bot.ask_config.allow(206)
    flow_bot.ask_history[206] = [("q", "a")]
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    await fake_discord.command("askallow", fake_discord.interaction(owner, channel),
                               user=fake_discord.users[206], remove=True)
    assert 206 not in flow_bot.ask_history
