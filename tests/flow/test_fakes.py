"""The fakes themselves: isinstance checks the bot makes, Discord's rules they enforce, the fake model server."""
import aiohttp
import discord
import pytest

from fakes import FakeDiscord, echo_translator, forbidden


def test_isinstance_checks_the_bot_makes(fake_discord):
    guild = fake_discord.guilds[111]
    channel, thread, member = fake_discord.channels[3000], fake_discord.channels[3100], guild.get_member(206)
    assert isinstance(channel, discord.abc.Messageable) and isinstance(channel, discord.TextChannel)
    assert isinstance(thread, discord.abc.Messageable) and isinstance(thread, discord.Thread)
    assert isinstance(member, discord.Member) and isinstance(member, discord.abc.Snowflake)
    assert isinstance(fake_discord.users[206], discord.User) and isinstance(guild, discord.Guild)
    message = fake_discord.message(channel, member, "hallo")
    assert isinstance(message, discord.Message)


def test_real_properties_work(fake_discord):
    guild = fake_discord.guilds[111]
    channel, thread, member = fake_discord.channels[3000], fake_discord.channels[3100], guild.get_member(206)
    message = fake_discord.message(channel, member, "hallo")
    assert member.display_name == "Frieda" and member.mention == "<@206>" and not member.bot
    assert member.display_avatar.url.startswith("https://cdn.discordapp.com/embed/avatars/")
    assert channel.mention == "<#3000>" and channel.type is discord.ChannelType.text
    assert thread.parent_id == 3000 and thread.type is discord.ChannelType.public_thread
    assert message.jump_url == f"https://discord.com/channels/111/3000/{message.id}"
    assert message.created_at > discord.utils.snowflake_time(0)
    assert guild.me.id == fake_discord.bot_user.id and guild.me.bot
    assert guild.owner.id == 205 and guild.get_channel_or_thread(3100) is thread
    assert not hasattr(thread, "get_member")  # like the real discord.Thread


def test_permissions(fake_discord):
    channel = fake_discord.channels[3000]
    member, admin = fake_discord.member_of(111, 206), fake_discord.member_of(111, 205)
    assert channel.permissions_for(member).read_message_history and not channel.permissions_for(member).administrator
    assert admin.guild_permissions.administrator and channel.permissions_for(admin).manage_threads
    channel.overrides[206] = discord.Permissions.none()
    assert not fake_discord.interaction(member, channel).permissions.view_channel


async def test_history_follows_discord_order(fake_discord):
    channel, author = fake_discord.channels[3001], fake_discord.member_of(111, 206)
    first, second, third = (fake_discord.message(channel, author, text) for text in "abc")
    assert [m.content async for m in channel.history(limit=10)] == ["c", "b", "a"]
    assert [m.content async for m in channel.history(limit=10, before=third)] == ["b", "a"]
    assert [m.content async for m in channel.history(limit=1, after=discord.Object(first.id - 1))] == ["a"]
    window = channel.history(limit=5, after=discord.Object(first.id), before=discord.Object(third.id + 1))
    assert [m.content async for m in window] == ["b", "c"]


async def test_send_records_and_enforces_discord_limits(fake_discord):
    channel = fake_discord.channels[3000]
    posted = await channel.send(embed=discord.Embed(description="hi"))
    assert channel.sent[-1].embed.description == "hi" and posted in channel.messages
    assert posted.author.id == fake_discord.bot_user.id
    with pytest.raises(discord.HTTPException, match="max 4096"):
        await channel.send(embed=discord.Embed(description="x" * 4097))
    with pytest.raises(discord.HTTPException, match="empty"):
        await channel.send("")
    channel.raise_on["send"] = forbidden()
    with pytest.raises(discord.Forbidden):
        await channel.send("hi")


async def test_interaction_rules(fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    with pytest.raises(discord.NotFound):
        await interaction.followup.send("too early")
    await interaction.response.defer(ephemeral=True)
    with pytest.raises(discord.InteractionResponded):
        await interaction.response.send_message("twice")
    await interaction.followup.send("first", ephemeral=False)
    await interaction.followup.send("second", ephemeral=False)
    assert [(s.content, s.ephemeral) for s in interaction.replies] == [("first", True), ("second", False)]
    assert interaction.replies[1].message in fake_discord.channels[3000].messages


async def test_model_server_scripts_and_records(fake_model):
    fake_model.reply("hello").reply(status=429, retry_after=7)
    fake_model.handler = echo_translator(prefix=">")
    async with aiohttp.ClientSession() as session:
        async def post(text):
            body = {"model": "m", "messages": [{"role": "user", "content": text}]}
            async with session.post(fake_model.endpoint, json=body, headers={"Authorization": "Bearer k"}) as r:
                return r.status, r.headers.get("Retry-After"), await r.json(content_type=None)
        assert (await post("a"))[2]["choices"][0]["message"]["content"] == "hello"
        assert (await post("b"))[:2] == (429, "7")
        assert (await post('{"text": "hallo"}'))[2]["choices"][0]["message"]["content"] == '{"translation": ">hallo", "source_language": "de"}'
    assert [r.api_key for r in fake_model.requests] == ["k", "k", "k"] and fake_model.requests[0].user == "a"


def test_empty_world_builders():
    world = FakeDiscord()
    guild = world.guild(1, "solo", owner_id=7)
    owner = world.member(guild, 7, "Boss")
    channel = world.text_channel(guild, 10)
    private = world.thread(channel, 11, private=True, members=[7])
    archived = world.thread(channel, 12, archived=True)
    assert guild.owner is owner and private.type is discord.ChannelType.private_thread and 7 in private.joined
    assert guild.get_channel_or_thread(12) is None and world.get_channel(12) is None and archived.archived
