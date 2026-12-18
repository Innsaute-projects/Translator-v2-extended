"""BH-CM-14 (decision W3-8): /autotranslate channel has a third choice, "follow server", that drops the override."""
import json


def _admin(fake_discord):
    return fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])


async def test_follow_server_drops_the_override(flow_bot, fake_discord, data_dir):
    await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="off")
    assert flow_bot.auto_translate.is_enabled(111, 3000) is False
    reply = await fake_discord.command("autotranslate server", _admin(fake_discord), enabled="on")
    follow = await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="follow")
    assert follow.last.content == "✅ <#3000> now follows the server setting (**ON**)."
    assert 3000 not in json.loads((data_dir / "auto_translate.json").read_text())["111"]["channels"]
    await fake_discord.command("autotranslate server", _admin(fake_discord), enabled="off")
    assert flow_bot.auto_translate.is_enabled(111, 3000) is False  # follows the server, which is off now


async def test_follow_server_without_an_override_changes_nothing(flow_bot, fake_discord):
    reply = await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="follow")
    assert reply.last.content == "ℹ️ <#3000> has no setting of its own; it already follows the server setting (**ON**)."


async def test_a_thread_says_what_it_follows(flow_bot, fake_discord):
    thread = fake_discord.channels[3100]  # under #general (3000)
    await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="off", channel=thread)
    parent_has_no_setting = await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="follow", channel=thread)
    assert parent_has_no_setting.last.content == "✅ <#3100> now follows the server setting (**ON**)."
    await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="off")  # its channel, #general
    await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="on", channel=thread)
    parent_is_off = await fake_discord.command("autotranslate channel", _admin(fake_discord), enabled="follow", channel=thread)
    assert parent_is_off.last.content == "✅ <#3100> now follows <#3000> (**OFF**)."
    assert flow_bot.auto_translate.is_enabled(111, 3100, 3000) is False
