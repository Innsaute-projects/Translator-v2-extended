"""NEW-1 (W3-6): removing the last key says nothing is translated, not that translation is paused."""


async def test_removing_the_last_key_says_messages_are_skipped(flow_bot, fake_discord):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key1")
    last = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key2")
    assert last.last.content == ("✅ Removed `key2`.\n-# No keys left: nothing is translated until you add one; "
                                 "messages sent meanwhile are skipped.")
