"""End-to-end flows through the real bot code, with Discord and the model API faked (task 4)."""
import json
import time

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
ENGLISH = "Good morning, how are you all today? I hope you slept well."


async def test_foreign_message_in_activated_guild_is_translated_and_posted(flow_bot, fake_discord, fake_model):
    fake_model.translations(ENGLISH, source="de")
    channel, author = fake_discord.channels[3001], fake_discord.member_of(111, 206)

    message = await fake_discord.say(channel, author, GERMAN)
    posts = await fake_discord.until(lambda: channel.sent, what="a translation posted in #translate-on")

    embed = posts[0].embed
    assert embed.description == ENGLISH
    assert embed.author.name == "Frieda  (de → en)"
    assert [(f.name, f.value) for f in embed.fields] == [
        ("Original", GERMAN), ("Source", f"[Jump to message]({message.jump_url})")]
    assert embed.timestamp == message.created_at
    [request] = fake_model.requests
    assert request.api_key == "test-key-1"
    assert request.payload == {"server": channel.guild.name, "channels": [  # task 37 (P5): per-channel transcripts
        {"name": channel.name, "transcript": [{"id": 0, "author": "Frieda", "text": GERMAN}]}]}
    assert "Kirito" in request.system  # guild 111's glossary goes into the prompt
    assert flow_bot.stats.get(111)["total"] == 13  # fixture total 12, plus this one


async def test_message_in_unactivated_guild_is_ignored(flow_bot, fake_discord, fake_model):
    channel = fake_discord.channels[5000]
    await fake_discord.say(channel, fake_discord.member_of(333, 206), GERMAN)
    await fake_discord.settle()
    assert channel.sent == [] and fake_model.requests == []


async def test_translate_with_typed_text_answers_ephemerally(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": "Thank you very much", "source_language": "de"})
    channel = fake_discord.channels[3000]
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), channel)

    await fake_discord.command("translate text", interaction, text="Vielen Dank")

    assert interaction.response.deferred_ephemeral is True
    reply = interaction.last
    assert (reply.kind, reply.ephemeral) == ("followup", True)
    assert reply.embed.description == "Thank you very much"
    assert reply.embed.author.name == "Translate  (de → en)"
    assert channel.messages == []  # nothing public
    assert fake_model.requests[0].payload == {  # task 37 (P5): typed text goes alone, with no author or context
        "server": channel.guild.name, "channel": channel.name, "transcript": [{"id": 0, "text": "Vielen Dank"}],
        "query": ""}


async def test_glossary_add_persists_to_data_dir(flow_bot, fake_discord, data_dir):
    channel = fake_discord.channels[3000]
    admin = fake_discord.interaction(fake_discord.member_of(111, 205), channel)
    await fake_discord.command("glossary add", admin, term="  Excalibur ")
    assert (admin.last.content, admin.last.ephemeral) == ("✅ Added `Excalibur` to the glossary.", True)
    assert json.loads((data_dir / "glossary.json").read_text())["111"] == ["Kirito", "GG", "Excalibur"]

    member = fake_discord.interaction(fake_discord.member_of(111, 206), channel)
    await fake_discord.command("glossary add", member, term="Durandal")
    assert member.last.content == "Only the server owner or an administrator can do this."
    assert "Durandal" not in (data_dir / "glossary.json").read_text()


async def test_rate_limit_429_puts_the_key_on_cooldown(flow_bot, fake_discord, fake_model):
    fake_model.reply(status=429, retry_after=5)
    fake_model.reply_json({"translation": "Hello everyone", "source_language": "de"})
    fake_model.reply_json({"translation": "Good night", "source_language": "de"})
    key1, key2 = flow_bot.keys.keys
    channel, user = fake_discord.channels[3000], fake_discord.member_of(111, 206)

    first = await fake_discord.command("translate text", fake_discord.interaction(user, channel), text="Hallo zusammen")

    assert [r.api_key for r in fake_model.requests] == ["test-key-1", "test-key-2"]  # failed over to key2
    assert first.last.embed.description == "Hello everyone"
    # backoff = min(60 * 2**(strikes-1), 600) = 60 s; cooldown = max(Retry-After 5, 60) = 60 s
    assert (key1.strikes, key1.failures, key1.last_error) == (1, 1, "HTTP 429")
    assert 55 < key1.cooldown_until - time.monotonic() <= 60
    assert key1.status().startswith("cooling down") and key2.status() == "ready"

    await fake_discord.command("translate text", fake_discord.interaction(user, channel), text="Gute Nacht")
    assert fake_model.requests[-1].api_key == "test-key-2"  # key1 is skipped while it cools down


async def test_status_in_unactivated_guild(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(333, 206), fake_discord.channels[5000])
    await fake_discord.command("status", interaction)
    assert interaction.last.content == "This server is NOT activated. The bot owner must use `/password` to activate."
    assert interaction.last.ephemeral is True


async def test_password_activates_a_guild(flow_bot, fake_discord, data_dir):
    channel = fake_discord.channels[5000]
    owner = fake_discord.member_of(333, 100)
    interaction = await fake_discord.command("password", fake_discord.interaction(owner, channel), password="test-password")
    assert (interaction.last.content, interaction.last.ephemeral) == (
        "✅ This server is now activated. Mods can now use bot commands.", False)
    assert interaction.last.message in channel.messages  # a public answer is a channel message
    assert 333 in json.loads((data_dir / "authorized_servers.json").read_text())["authorized_guild_ids"]


async def test_reaction_translates_publicly_and_delete_leaves_the_post(flow_bot, fake_discord, fake_model):
    fake_model.reply_json({"translation": ENGLISH, "source_language": "de"})
    channel = fake_discord.channels[3002]  # auto-translation is off here; the reaction still works
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)

    await fake_discord.react(message, fake_discord.member_of(111, 205))

    [post] = channel.sent
    assert post.embed.author.name == "🔦 Frieda  (de → en)"
    assert post.embed.footer.text == "Requested by Mod via 🌐 reaction"
    await fake_discord.delete(message)
    assert not post.message.deleted and post.message in channel.messages  # decisions.md W3-1


async def test_translate_context_menu_replies_privately(flow_bot, fake_discord, fake_model):
    fake_model.translations(ENGLISH, source="de")
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    interaction = fake_discord.interaction(fake_discord.member_of(111, 201), channel)

    await fake_discord.context_menu("Translate", interaction, message)
    reply = await fake_discord.until(lambda: interaction.replies, what="the Translate reply")

    assert (reply[0].kind, reply[0].ephemeral) == ("followup", True)
    assert reply[0].embed.description == ENGLISH and reply[0].embed.author.name.startswith("🔦 ")
    await fake_discord.settle()
    assert channel.sent == []


async def test_settle_waits_for_batch_window_and_dispatch(flow_bot, fake_discord, fake_model):
    fake_model.translations(ENGLISH, source="de")
    channel, author = fake_discord.channels[3000], fake_discord.member_of(111, 206)
    fake_discord.message(channel, fake_discord.member_of(111, 205), "Hallo Frieda!")
    await fake_discord.say(channel, author, GERMAN)
    await fake_discord.settle()
    assert channel.sent[0].embed.description == ENGLISH
    assert fake_model.requests[0].transcripts == [[{"author": "Mod", "text": "Hallo Frieda!"},
                                                   {"id": 0, "author": "Frieda", "text": GERMAN}]]


async def test_group_choice_and_autocomplete_commands(flow_bot, fake_discord, fake_model, data_dir):
    owner = fake_discord.member_of(111, 100)
    channel = fake_discord.channels[3000]
    added = await fake_discord.command("apikey add", fake_discord.interaction(owner, channel),
                                       url=fake_model.url, model="m", interval=1)
    assert added.last.content == f"✅ Added `key3`: `m` at `127.0.0.1:{fake_model.port}`, waiting 1s between calls."
    assert flow_bot.keys.get("key3").url == fake_model.endpoint
    choices = await fake_discord.autocomplete("apikey remove", "name", fake_discord.interaction(owner, channel), "3")
    assert [c.value for c in choices] == ["key3"]

    admin = fake_discord.interaction(fake_discord.member_of(111, 205), channel)
    await fake_discord.command("autotranslate channel", admin, enabled="off", channel=channel)
    assert admin.last.content == "✅ Auto-translation is now **OFF** in <#3000>."
    assert json.loads((data_dir / "auto_translate.json").read_text())["111"]["channels"]["3000"] is False
