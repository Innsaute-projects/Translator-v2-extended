"""BH-ST-7, command half (decision W3): a reply after a store change adds the save warning when that save failed."""
import os

import pytest

NOTE = "-# ⚠️ Couldn't save to disk: this lasts until the bot restarts."


@pytest.fixture
def disk_full(monkeypatch):
    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)


def _admin(fake_discord):
    return fake_discord.interaction(fake_discord.member_of(111, 205), fake_discord.channels[3000])


def _owner(fake_discord):
    return fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])


def _dm_owner(fake_discord):
    return fake_discord.interaction(fake_discord.users[100], None)


async def test_activation_keeps_its_reply_and_adds_the_note(flow_bot, fake_discord, disk_full):
    flow_bot.auth.guild_ids.discard(111)
    interaction = await fake_discord.command("password", _owner(fake_discord), password="test-password")
    assert interaction.last.content == "✅ This server is now activated. Mods can now use bot commands.\n" + NOTE


async def test_api_keys_add_and_remove_add_the_note(flow_bot, fake_discord, disk_full):
    added = await fake_discord.command("apikey add", _owner(fake_discord), url="https://x.test/v1", model="m")
    assert added.last.content.endswith("\n" + NOTE) and added.last.content.startswith("✅ Added `key3`")
    removed = await fake_discord.command("apikey remove", _owner(fake_discord), name="key3")
    assert removed.last.content == "✅ Removed `key3`.\n" + NOTE


async def test_glossary_add_and_remove_add_the_note(flow_bot, fake_discord, disk_full):
    added = await fake_discord.command("glossary add", _admin(fake_discord), term="Excalibur")
    assert added.last.content == "✅ Added `Excalibur` to the glossary.\n" + NOTE
    removed = await fake_discord.command("glossary remove", _admin(fake_discord), term="Excalibur")
    assert removed.last.content == "✅ Removed `Excalibur` from the glossary.\n" + NOTE


async def test_auto_translate_settings_and_mutes_add_the_note(flow_bot, fake_discord, disk_full):
    member = fake_discord.member_of(111, 206)
    for name, options in [
        ("autotranslate server", {"enabled": "off"}),
        ("autotranslate channel", {"enabled": "off"}),
        ("autotranslate exclude", {"excluded": "on"}),
        ("autotranslate mute", {"user": member, "duration": "2h"}),
        ("autotranslate unmute", {"user": member}),
    ]:
        interaction = await fake_discord.command(name, _admin(fake_discord), **options)
        assert interaction.last.content.endswith("\n" + NOTE), name


async def test_ask_settings_add_the_note(flow_bot, fake_discord, disk_full):
    user = fake_discord.users[203]
    for name, options in [
        ("asksystem", {"prompt": "Be brief."}),
        ("asksystem", {"prompt": "reset"}),
        ("askallow", {"user": user}),
        ("askallow", {"user": user, "system": True}),
        ("askallow", {"user": user, "system": False}),
        ("askallow", {"user": user, "remove": True}),
        ("askaccess", {"enabled": True}),
    ]:
        interaction = await fake_discord.command(name, _dm_owner(fake_discord), **options)
        assert interaction.last.content.endswith("\n" + NOTE), (name, options)


async def test_no_note_when_the_save_worked_or_nothing_changed(flow_bot, fake_discord, disk_full, monkeypatch):
    unchanged = await fake_discord.command("glossary add", _admin(fake_discord), term="Kirito")
    assert unchanged.last.content == "`Kirito` is already in the glossary."
    monkeypatch.undo()
    saved = await fake_discord.command("glossary add", _admin(fake_discord), term="Excalibur")
    assert saved.last.content == "✅ Added `Excalibur` to the glossary."


async def test_askallow_remove_of_a_user_who_only_has_a_prompt_adds_the_note(flow_bot, fake_discord, disk_full):
    flow_bot.ask_config.user_system_prompts[203] = "Be brief."
    interaction = await fake_discord.command("askallow", _dm_owner(fake_discord), user=fake_discord.users[203], remove=True)
    assert interaction.last.content.endswith("wasn't on the `/ask` allow-list.\n" + NOTE)
    assert 203 not in flow_bot.ask_config.user_system_prompts
