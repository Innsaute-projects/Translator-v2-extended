"""Task 28 (multi-server M2b): /config show|set|reset per server (proposal 3.7, contract v2 A3), with two servers.

Guilds 111 (Alpha) and 222 (Beta) are both activated; 205 administers both, 206 is a plain member, 100 is the bot owner
(a member of both, not an administrator)."""
import os
from unittest.mock import MagicMock

import discord
import pytest

from translatebot.commands import admin
from translatebot.config import SETTINGS, GuildSettings, cfg, config_problems

SERVER_NOTE = "\n-# This setting applies to this server only."
GLOBAL_NOTE = "\n-# This setting is bot-wide — it affects every server."
SAVE_NOTE = "\n-# ⚠️ Couldn't save to disk: this lasts until the bot restarts."
DENIED = "Only the server owner, an administrator or the bot owner can view or change this server's settings."
ALPHA, BETA = (111, 3000), (222, 4000)
TARGET_DESC = "Language messages are translated into (a code like en, ja, zh-cn)."


async def _run(fake_discord, action, user_id, where=ALPHA, **options):
    guild_id, channel_id = where
    interaction = fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])
    await fake_discord.command(f"config {action}", interaction, **options)
    return interaction.last


def _env_lines():
    return admin.ENV_FILE.read_text(encoding="utf-8").splitlines() if admin.ENV_FILE.exists() else []


# --- set: a server's change stays in that server ---

async def test_a_server_change_applies_to_that_server_only(flow_bot, fake_discord):
    reply = await _run(fake_discord, "set", 205, BETA, key="TARGET_LANGUAGE", value="ja")
    assert reply.content == "✅ `TARGET_LANGUAGE` updated to `ja`." + SERVER_NOTE
    assert flow_bot.settings_for(222).TARGET_LANGUAGE == "ja"
    assert flow_bot.settings_for(111).TARGET_LANGUAGE == "en" and cfg.TARGET_LANGUAGE == "en"
    assert not any(line.startswith("TARGET_LANGUAGE") for line in _env_lines())


async def test_a_plain_member_can_neither_view_nor_change(flow_bot, fake_discord):
    for action, options in (("show", {}), ("set", {"key": "MIN_TEXT_LENGTH", "value": "3"}),
                            ("reset", {"key": "MIN_TEXT_LENGTH"})):
        assert (await _run(fake_discord, action, 206, **options)).content == DENIED
    assert flow_bot.guild_config.overrides(111) == {}


async def test_the_bot_owner_changes_a_server_setting_without_being_admin(flow_bot, fake_discord):
    reply = await _run(fake_discord, "set", 100, BETA, key="MIN_TEXT_LENGTH", value="3")
    assert reply.content == "✅ `MIN_TEXT_LENGTH` updated to `3`." + SERVER_NOTE
    assert flow_bot.settings_for(222).MIN_TEXT_LENGTH == 3 and flow_bot.settings_for(111).MIN_TEXT_LENGTH == 8


@pytest.mark.parametrize("key", ["API_CALL_INTERVAL_SECONDS", "ENABLE_REASONING", "REASONING_EFFORT",
                                 "ASK_DAILY_LIMIT", "MAX_CONTEXT_TOKENS"])
async def test_bot_wide_keys_are_the_bot_owners(flow_bot, fake_discord, key):
    value = {"ENABLE_REASONING": "false", "REASONING_EFFORT": "high"}.get(key, "7")
    before = getattr(cfg, key)
    reply = await _run(fake_discord, "set", 205, BETA, key=key, value=value)
    assert reply.content == f"Only the bot owner can change {key}."
    assert getattr(cfg, key) == before
    owner = await _run(fake_discord, "set", 100, BETA, key=key, value=value, scope="server")  # always bot-wide
    assert owner.content.endswith(GLOBAL_NOTE) and getattr(cfg, key) == SETTINGS[key].parse(value)
    assert f"{key}='{value}'" in _env_lines()


async def test_a_bot_wide_value_is_inherited_until_a_server_sets_its_own(flow_bot, fake_discord):
    refused = await _run(fake_discord, "set", 205, BETA, key="MIN_TEXT_LENGTH", value="3", scope="global")
    assert refused.content == "Only the bot owner can change the bot-wide MIN_TEXT_LENGTH."
    await _run(fake_discord, "set", 205, ALPHA, key="MIN_TEXT_LENGTH", value="12")
    reply = await _run(fake_discord, "set", 100, BETA, key="MIN_TEXT_LENGTH", value="3", scope="global")
    assert reply.content == "✅ `MIN_TEXT_LENGTH` updated to `3`." + GLOBAL_NOTE
    assert (flow_bot.settings_for(222).MIN_TEXT_LENGTH, flow_bot.settings_for(222).source("MIN_TEXT_LENGTH")) == (3, "global")
    assert flow_bot.settings_for(111).MIN_TEXT_LENGTH == 12
    assert "MIN_TEXT_LENGTH='3'" in _env_lines()


@pytest.mark.parametrize("action", ["set", "reset"])
async def test_a_server_key_has_no_bot_wide_value(flow_bot, fake_discord, action):
    options = {"value": "dedicated_channel"} if action == "set" else {}
    reply = await _run(fake_discord, action, 100, ALPHA, key="OUTPUT_MODE", scope="global", **options)
    assert reply.content == "❌ `OUTPUT_MODE` is set per server; it has no bot-wide value."
    assert cfg.OUTPUT_MODE == "same_channel" and flow_bot.guild_config.overrides(111) == {}


# --- set: channels must belong to the server (L3, L4) ---

@pytest.mark.parametrize("key", ["LOG_CHANNEL_ID", "TRANSLATIONS_CHANNEL_ID"])
async def test_a_channel_setting_must_name_a_channel_of_this_server(flow_bot, fake_discord, key):
    for value in ("3000", "999"):  # Alpha's channel, and no channel at all
        reply = await _run(fake_discord, "set", 205, BETA, key=key, value=value)
        assert reply.content == (f"❌ Invalid value for `{key}`: must be a text channel of this server"
                                 f"\n-# {SETTINGS[key].description}")
    assert flow_bot.guild_config.overrides(222) == {}
    reply = await _run(fake_discord, "set", 205, BETA, key=key, value="4001")
    assert reply.content == f"✅ `{key}` updated to `4001`." + SERVER_NOTE
    assert getattr(flow_bot.settings_for(222), key) == 4001 and getattr(flow_bot.settings_for(111), key) is None


async def test_only_text_and_announcement_channels_are_accepted(flow_bot, fake_discord):
    beta = fake_discord.guilds[222]
    beta._channels[4005] = MagicMock(spec=discord.VoiceChannel, id=4005)  # voice (also Messageable in discord.py)
    news = fake_discord.text_channel(beta, 4006, "announcements")
    news._type = discord.ChannelType.news.value
    voice = await _run(fake_discord, "set", 205, BETA, key="LOG_CHANNEL_ID", value="4005")
    assert voice.content == ("❌ Invalid value for `LOG_CHANNEL_ID`: must be a text channel of this server"
                             f"\n-# {SETTINGS['LOG_CHANNEL_ID'].description}")
    assert (await _run(fake_discord, "set", 205, BETA, key="LOG_CHANNEL_ID", value="4006")).content.startswith("✅")
    assert flow_bot.settings_for(222).LOG_CHANNEL_ID == 4006


async def test_the_bot_owner_may_point_the_bot_wide_log_channel_anywhere(flow_bot, fake_discord):
    reply = await _run(fake_discord, "set", 100, BETA, key="LOG_CHANNEL_ID", value="3000", scope="global")
    assert reply.content.startswith("✅") and cfg.LOG_CHANNEL_ID == 3000


# --- set and reset: cross-setting rules on the server's effective values ---

async def test_dedicated_mode_needs_this_servers_channel_first(flow_bot, fake_discord):
    refused = await _run(fake_discord, "set", 205, BETA, key="OUTPUT_MODE", value="dedicated_channel")
    assert refused.content == ("❌ Invalid value for `OUTPUT_MODE`: "
                               "TRANSLATIONS_CHANNEL_ID is required when OUTPUT_MODE=dedicated_channel"
                               "\n-# Post translations under each message, or all in one channel.")
    await _run(fake_discord, "set", 205, BETA, key="TRANSLATIONS_CHANNEL_ID", value="4001")
    assert (await _run(fake_discord, "set", 205, BETA, key="OUTPUT_MODE", value="dedicated_channel")).content.startswith("✅")
    blocked = await _run(fake_discord, "reset", 205, BETA, key="TRANSLATIONS_CHANNEL_ID")
    assert blocked.content == ("❌ Can't reset `TRANSLATIONS_CHANNEL_ID`: "
                               "TRANSLATIONS_CHANNEL_ID is required when OUTPUT_MODE=dedicated_channel")
    assert flow_bot.guild_config.overrides(222) == {"OUTPUT_MODE": "dedicated_channel", "TRANSLATIONS_CHANNEL_ID": "4001"}
    assert flow_bot.settings_for(111).OUTPUT_MODE == "same_channel"


async def test_a_servers_batch_rule_uses_its_own_values(flow_bot, fake_discord):
    # flow_bot's bot-wide BATCH_WINDOW_SECONDS is 0.01; Beta's own window of 20 then needs Beta's age >= 20.
    await _run(fake_discord, "set", 205, BETA, key="MAX_BATCH_AGE_SECONDS", value="40")
    assert (await _run(fake_discord, "set", 205, BETA, key="BATCH_WINDOW_SECONDS", value="20")).content.startswith("✅")
    refused = await _run(fake_discord, "set", 205, BETA, key="MAX_BATCH_AGE_SECONDS", value="10")
    assert refused.content.startswith("❌ Invalid value for `MAX_BATCH_AGE_SECONDS`: MAX_BATCH_AGE_SECONDS must be >= "
                                      "BATCH_WINDOW_SECONDS\n-# ")
    assert (await _run(fake_discord, "set", 205, ALPHA, key="MAX_BATCH_AGE_SECONDS", value="10")).content.startswith("✅")


async def test_a_bot_wide_change_may_not_break_a_server_that_inherits_it(flow_bot, fake_discord):
    # flow_bot's bot-wide BATCH_WINDOW_SECONDS is 0.01 and MAX_BATCH_AGE_SECONDS 30; Alpha has its own window of 20.
    await _run(fake_discord, "set", 205, ALPHA, key="BATCH_WINDOW_SECONDS", value="20")
    await _run(fake_discord, "set", 205, BETA, key="MAX_BATCH_AGE_SECONDS", value="40")  # Beta keeps its own age
    refused = await _run(fake_discord, "set", 100, ALPHA, key="MAX_BATCH_AGE_SECONDS", value="10", scope="global")
    assert refused.content == ("❌ That would break the settings of server 111 (MAX_BATCH_AGE_SECONDS must be >= "
                               "BATCH_WINDOW_SECONDS). Change or reset its own value first.")
    assert cfg.MAX_BATCH_AGE_SECONDS == 30.0 and not any(line.startswith("MAX_BATCH_AGE") for line in _env_lines())
    await _run(fake_discord, "reset", 205, ALPHA, key="BATCH_WINDOW_SECONDS")
    allowed = await _run(fake_discord, "set", 100, ALPHA, key="MAX_BATCH_AGE_SECONDS", value="10", scope="global")
    assert allowed.content.startswith("✅") and cfg.MAX_BATCH_AGE_SECONDS == 10.0


async def test_a_bot_wide_reset_may_not_break_a_server_that_inherits_it(flow_bot, fake_discord):
    await _run(fake_discord, "set", 205, ALPHA, key="MAX_BATCH_AGE_SECONDS", value="3")
    await _run(fake_discord, "set", 205, BETA, key="MAX_BATCH_AGE_SECONDS", value="2")
    # The built-in BATCH_WINDOW_SECONDS (5) is longer than both servers' own max age.
    refused = await _run(fake_discord, "reset", 100, ALPHA, key="BATCH_WINDOW_SECONDS", scope="global")
    assert refused.content == (
        "❌ That would break the settings of server 111 (MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS), "
        "server 222 (MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS). Change or reset their own values first.")
    assert cfg.BATCH_WINDOW_SECONDS == 0.01


async def test_only_activated_servers_the_bot_is_in_can_block_a_bot_wide_change(flow_bot, fake_discord):
    await _run(fake_discord, "set", 205, ALPHA, key="BATCH_WINDOW_SECONDS", value="20")
    flow_bot.guild_config.set(333, "BATCH_WINDOW_SECONDS", "20")  # Gamma: not activated
    flow_bot.guild_config.set(444, "BATCH_WINDOW_SECONDS", "20")  # a server the bot is not in
    flow_bot.auth.guild_ids.add(444)
    refused = await _run(fake_discord, "set", 100, ALPHA, key="MAX_BATCH_AGE_SECONDS", value="10", scope="global")
    assert refused.content == ("❌ That would break the settings of server 111 (MAX_BATCH_AGE_SECONDS must be >= "
                               "BATCH_WINDOW_SECONDS). Change or reset its own value first.")
    flow_bot.auth.guild_ids.discard(111)  # Alpha deactivated: nothing counts any more
    allowed = await _run(fake_discord, "set", 100, BETA, key="MAX_BATCH_AGE_SECONDS", value="10", scope="global")
    assert allowed.content.startswith("✅") and cfg.MAX_BATCH_AGE_SECONDS == 10.0
    assert flow_bot.guild_config.overrides(333)["BATCH_WINDOW_SECONDS"] == "20"  # stored values stay


def test_config_problems_checks_the_values_it_is_given():
    values = {key: getattr(cfg, key) for key in SETTINGS}
    sources = dict.fromkeys(SETTINGS, "default")
    ok = GuildSettings(values, sources)
    assert config_problems(ok) == []
    assert config_problems(ok.with_value("OUTPUT_MODE", "dedicated_channel")) == [
        "TRANSLATIONS_CHANNEL_ID is required when OUTPUT_MODE=dedicated_channel"]
    assert ok.OUTPUT_MODE == "same_channel"  # with_value copies


# --- reset ---

async def test_reset_drops_the_server_value_and_inherits_again(flow_bot, fake_discord):
    cfg.MIN_TEXT_LENGTH = 4  # a bot-wide value from .env
    none = await _run(fake_discord, "reset", 205, BETA, key="MIN_TEXT_LENGTH")
    assert none.content == "`MIN_TEXT_LENGTH` has no value of its own in this server; it uses the bot-wide value `4`."
    await _run(fake_discord, "set", 205, BETA, key="MIN_TEXT_LENGTH", value="12")
    await _run(fake_discord, "set", 205, ALPHA, key="MIN_TEXT_LENGTH", value="20")
    reply = await _run(fake_discord, "reset", 205, BETA, key="MIN_TEXT_LENGTH")
    assert reply.content == "✅ `MIN_TEXT_LENGTH` is back to the bot-wide value `4`." + SERVER_NOTE
    assert flow_bot.guild_config.overrides(222) == {} and flow_bot.settings_for(111).MIN_TEXT_LENGTH == 20


async def test_bot_wide_reset_removes_the_env_line_and_goes_back_to_the_default(flow_bot, fake_discord):
    await _run(fake_discord, "set", 100, ALPHA, key="ASK_DAILY_LIMIT", value="50")
    assert "ASK_DAILY_LIMIT='50'" in _env_lines()
    refused = await _run(fake_discord, "reset", 205, ALPHA, key="ASK_DAILY_LIMIT")
    assert refused.content == "Only the bot owner can change ASK_DAILY_LIMIT." and cfg.ASK_DAILY_LIMIT == 50
    reply = await _run(fake_discord, "reset", 100, ALPHA, key="ASK_DAILY_LIMIT")
    assert reply.content == "✅ `ASK_DAILY_LIMIT` is back to the default value `20`." + GLOBAL_NOTE
    assert cfg.ASK_DAILY_LIMIT == 20 and not any(line.startswith("ASK_DAILY_LIMIT") for line in _env_lines())


# --- revision: an invalidating change marks that server's cache stale ---

async def test_invalidating_changes_bump_the_right_revision(flow_bot, fake_discord, monkeypatch):
    bumps = []
    monkeypatch.setattr(flow_bot, "bump_revision", lambda guild_id=None: bumps.append(guild_id))
    await _run(fake_discord, "set", 205, BETA, key="TRANSLATION_NOTE_PERSONALITY", value="pirate")
    await _run(fake_discord, "reset", 205, BETA, key="TRANSLATION_NOTE_PERSONALITY")
    await _run(fake_discord, "set", 205, BETA, key="MIN_TEXT_LENGTH", value="3")  # does not shape translations
    await _run(fake_discord, "set", 100, BETA, key="TARGET_LANGUAGE", value="de", scope="global")
    assert bumps == [222, 222, None]


# --- show ---

async def test_show_lists_every_setting_with_its_source(flow_bot, fake_discord):
    await _run(fake_discord, "set", 205, BETA, key="TARGET_LANGUAGE", value="ja")
    cfg.MIN_TEXT_LENGTH = 4
    reply = await _run(fake_discord, "show", 205, BETA)
    assert reply.ephemeral and reply.content is None
    fields = {field.name: field.value for field in reply.embed.fields}
    assert list(fields) == list(SETTINGS)
    assert all(fields[key].endswith(f"\n*{setting.description}*") for key, setting in SETTINGS.items())
    assert fields["TARGET_LANGUAGE"] == f"`ja` · this server\n*{TARGET_DESC}*"
    assert fields["MIN_TEXT_LENGTH"].startswith("`4` · bot-wide\n")
    assert fields["OUTPUT_MODE"].startswith("`same_channel` · default\n")
    assert fields["ASK_DAILY_LIMIT"].startswith("`20` · default · bot owner only\n")
    alpha = await _run(fake_discord, "show", 205, ALPHA, key="TARGET_LANGUAGE")
    assert alpha.content == f"`TARGET_LANGUAGE`: `en` · default\n-# {TARGET_DESC}"


async def test_the_bot_owner_also_sees_the_bot_wide_value(flow_bot, fake_discord):
    await _run(fake_discord, "set", 205, BETA, key="TARGET_LANGUAGE", value="ja")
    owner = await _run(fake_discord, "show", 100, BETA, key="TARGET_LANGUAGE")
    assert owner.content == f"`TARGET_LANGUAGE`: `ja` · this server (bot-wide: `en`)\n-# {TARGET_DESC}"
    admin_view = await _run(fake_discord, "show", 205, BETA, key="TARGET_LANGUAGE")
    assert admin_view.content == f"`TARGET_LANGUAGE`: `ja` · this server\n-# {TARGET_DESC}"


# --- failed saves (decisions.md W3) ---

@pytest.fixture
def disk_full(monkeypatch):
    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)


async def test_a_failed_save_keeps_the_reply_and_adds_the_note(flow_bot, fake_discord, disk_full, monkeypatch):
    reply = await _run(fake_discord, "set", 205, BETA, key="MIN_TEXT_LENGTH", value="3")
    assert reply.content == "✅ `MIN_TEXT_LENGTH` updated to `3`." + SAVE_NOTE + SERVER_NOTE
    assert flow_bot.settings_for(222).MIN_TEXT_LENGTH == 3

    def env_broken(*args, **kwargs):
        raise OSError("read-only")
    monkeypatch.setattr(admin, "set_key", env_broken)
    owner = await _run(fake_discord, "set", 100, BETA, key="ASK_DAILY_LIMIT", value="9")
    assert owner.content == "✅ `ASK_DAILY_LIMIT` updated to `9`." + SAVE_NOTE + GLOBAL_NOTE
