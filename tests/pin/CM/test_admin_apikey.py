"""Characterization (pin) tests: /password, /status, /config, /apikey and the tree error handler, as they are now."""
import json

import discord
from discord import app_commands
from discord.app_commands.transformers import IdentityTransformer

from fakes.discord_fakes import forbidden
from translatebot.api.keys import ApiKey
from translatebot.commands import admin
from translatebot.config import cfg

OPTION_ERROR = "❌ I couldn't use one of those options (for example an archived thread or a member who left)."
GENERIC_ERROR = "❌ Something went wrong with that command. Please try again in a moment."
# pinned as-is: PASSWORD_ATTEMPT_COOLDOWN is a float (env default 10), so the text reads "10.0s"
COOLDOWN_TEXT = "⏱️ Please wait 10.0s between attempts."
NOT_ACTIVATED = "This server is NOT activated. The bot owner must use `/password` to activate."
GUILD_ONLY = "This command can only be used in a server."
CONFIG_DENIED = "Only the server owner, an administrator or the bot owner can view or change this server's settings."
NOTE = "\n-# This setting is bot-wide — it affects every server."
SERVER_NOTE = "\n-# This setting applies to this server only."


def _env_lines():
    """The per-test .env that /config writes (read through the module attribute, which the fixture patches)."""
    return admin.ENV_FILE.read_text(encoding="utf-8").splitlines()


async def _config(fake_discord, user_id, key, value=None, guild_id=111, channel_id=3000, **options):
    """`/config show key` without a value, else `/config set key value` (task 28 made /config a group)."""
    interaction = fake_discord.interaction(fake_discord.member_of(guild_id, user_id), fake_discord.channels[channel_id])
    if value is None:
        await fake_discord.command("config show", interaction, key=key)
    else:
        await fake_discord.command("config set", interaction, key=key, value=value, **options)
    return interaction.last


# --- tree error handler ---

async def test_transformer_error_gets_the_option_hint(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    transformer = IdentityTransformer(discord.AppCommandOptionType.user)
    await flow_bot.tree.on_error(interaction, app_commands.TransformerError("x", discord.AppCommandOptionType.user, transformer))
    [reply] = interaction.sent
    assert (reply.kind, reply.ephemeral, reply.content) == ("response", True, OPTION_ERROR)


async def test_other_errors_get_the_generic_answer(flow_bot, fake_discord):
    command = flow_bot.tree.get_command("status")
    for error in (app_commands.CommandInvokeError(command, RuntimeError("boom")), app_commands.AppCommandError("boom")):
        interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
        await flow_bot.tree.on_error(interaction, error)
        [reply] = interaction.sent
        assert (reply.kind, reply.ephemeral, reply.content) == ("response", True, GENERIC_ERROR)


async def test_error_after_defer_is_an_ephemeral_followup(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    await interaction.response.defer(ephemeral=True)
    await flow_bot.tree.on_error(interaction, app_commands.AppCommandError("boom"))
    assert [(s.kind, s.ephemeral) for s in interaction.sent] == [("defer", True), ("followup", True)]
    assert (interaction.last.kind, interaction.last.ephemeral, interaction.last.content) == ("followup", True, GENERIC_ERROR)


async def test_error_handler_swallows_a_failed_reply(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000])
    interaction.raise_on["response.send_message"] = forbidden()
    assert await flow_bot.tree.on_error(interaction, app_commands.AppCommandError("boom")) is None  # nothing escapes
    assert interaction.sent == [] and not interaction.response.is_done()


# --- /password ---

async def test_password_in_a_dm_is_refused_before_any_check(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.users[100], None)
    await fake_discord.command("password", interaction, password="test-password")
    assert (interaction.last.kind, interaction.last.ephemeral, interaction.last.content) == ("response", True, GUILD_ONLY)
    assert flow_bot.password_cooldowns == {}  # the guild check comes first, so no attempt is recorded
    assert flow_bot.auth.guild_ids == {111, 222}


async def test_password_by_a_plain_member_is_refused_and_starts_no_cooldown(flow_bot, fake_discord):
    channel = fake_discord.channels[5000]
    member = fake_discord.interaction(fake_discord.member_of(333, 206), channel)
    await fake_discord.command("password", member, password="test-password")
    assert (member.last.content, member.last.ephemeral) == ("Only the bot owner can activate servers.", True)
    # pinned as-is: the owner check runs before the cooldown, so a refused member never starts one
    assert flow_bot.password_cooldowns == {}
    assert flow_bot.auth.is_authorized(333) is False

    owner = fake_discord.interaction(fake_discord.member_of(333, 100), channel)
    await fake_discord.command("password", owner, password="wrong")
    assert (owner.last.content, owner.last.ephemeral) == ("❌ Incorrect password.", True)


async def test_correct_password_right_after_a_wrong_one_is_refused(flow_bot, fake_discord):
    channel = fake_discord.channels[5000]
    owner = fake_discord.member_of(333, 100)
    first = fake_discord.interaction(owner, channel)
    await fake_discord.command("password", first, password="nope")
    assert (first.last.content, first.last.ephemeral) == ("❌ Incorrect password.", True)

    retry = fake_discord.interaction(owner, channel)
    await fake_discord.command("password", retry, password="test-password")
    assert (retry.last.content, retry.last.ephemeral) == (COOLDOWN_TEXT, True)
    assert flow_bot.auth.is_authorized(333) is False


async def test_second_attempt_inside_the_cooldown_is_refused_even_with_a_wrong_password(flow_bot, fake_discord):
    channel = fake_discord.channels[5000]
    owner = fake_discord.member_of(333, 100)
    await fake_discord.command("password", fake_discord.interaction(owner, channel), password="one")
    second = fake_discord.interaction(owner, channel)
    await fake_discord.command("password", second, password="two")
    assert (second.last.content, second.last.ephemeral) == (COOLDOWN_TEXT, True)


async def test_correct_password_in_an_activated_server_says_so(flow_bot, fake_discord, data_dir):
    owner = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    await fake_discord.command("password", owner, password="test-password")
    assert (owner.last.content, owner.last.ephemeral) == ("This server is already activated.", True)
    assert json.loads((data_dir / "authorized_servers.json").read_text()) == {"authorized_guild_ids": [111, 222]}


async def test_correct_password_activates_333_publicly(flow_bot, fake_discord, data_dir):
    channel = fake_discord.channels[5000]
    owner = fake_discord.interaction(fake_discord.member_of(333, 100), channel)
    await fake_discord.command("password", owner, password="test-password")
    reply = owner.last
    assert (reply.kind, reply.ephemeral, reply.content) == (
        "response", False, "✅ This server is now activated. Mods can now use bot commands.")
    assert reply.message in channel.messages  # a public answer is also a channel message
    assert json.loads((data_dir / "authorized_servers.json").read_text()) == {"authorized_guild_ids": [111, 222, 333]}
    assert flow_bot.auth.is_authorized(333)

    status = fake_discord.interaction(fake_discord.member_of(333, 206), channel)
    await fake_discord.command("status", status)
    assert status.last.content == "This server is activated. Translations are running."


# --- /status ---

async def test_status_in_each_context(flow_bot, fake_discord):
    cases = [
        (fake_discord.interaction(fake_discord.member_of(111, 206), fake_discord.channels[3000]),
         "This server is activated. Translations are running."),
        (fake_discord.interaction(fake_discord.member_of(333, 206), fake_discord.channels[5000]), NOT_ACTIVATED),
        (fake_discord.interaction(fake_discord.users[100], None), GUILD_ONLY),
    ]
    for interaction, text in cases:
        await fake_discord.command("status", interaction)
        assert (interaction.last.kind, interaction.last.ephemeral, interaction.last.content) == ("response", True, text)


# --- /config (task 28: show|set|reset per server; bot-wide values and keys are the bot owner's) ---

async def test_bot_wide_setting_is_refused_to_admins_but_shown(flow_bot, fake_discord):
    change = await _config(fake_discord, 205, "ASK_DAILY_LIMIT", "5")
    assert (change.kind, change.ephemeral, change.content) == (
        "response", True, "Only the bot owner can change ASK_DAILY_LIMIT.")
    view = await _config(fake_discord, 205, "ASK_DAILY_LIMIT")
    assert view.content == ("`ASK_DAILY_LIMIT`: `20` · default · bot owner only\n"
                            "-# How many /ask questions each person gets per day (resets 00:00 UTC).")
    assert cfg.ASK_DAILY_LIMIT == 20
    assert not any(line.startswith("ASK_DAILY_LIMIT") for line in _env_lines())


async def test_config_is_refused_to_plain_members_even_to_view(flow_bot, fake_discord):
    change = await _config(fake_discord, 206, "MIN_TEXT_LENGTH", "12")
    assert (change.ephemeral, change.content) == (True, CONFIG_DENIED)
    view = await _config(fake_discord, 206, "MIN_TEXT_LENGTH")
    assert view.content == CONFIG_DENIED
    assert flow_bot.settings_for(111).MIN_TEXT_LENGTH == 8 and flow_bot.guild_config.overrides(111) == {}


async def test_bot_owner_changes_a_bot_wide_setting_without_being_admin(flow_bot, fake_discord):
    reply = await _config(fake_discord, 100, "ASK_DAILY_LIMIT", "25")
    assert (reply.ephemeral, reply.content) == (True, "✅ `ASK_DAILY_LIMIT` updated to `25`." + NOTE)
    assert cfg.ASK_DAILY_LIMIT == 25
    assert "ASK_DAILY_LIMIT='25'" in _env_lines()


async def test_config_needs_an_activated_server(flow_bot, fake_discord):
    reply = await _config(fake_discord, 205, "MIN_TEXT_LENGTH", guild_id=333, channel_id=5000)
    assert (reply.ephemeral, reply.content) == (True, "This server must be activated with `/password` first.")
    dm = fake_discord.interaction(fake_discord.users[100], None)
    await fake_discord.command("config show", dm, key="MIN_TEXT_LENGTH")
    assert dm.last.content == GUILD_ONLY


async def test_config_show_one_setting(flow_bot, fake_discord):
    reply = await _config(fake_discord, 205, "MIN_TEXT_LENGTH")
    assert (reply.kind, reply.ephemeral, reply.content) == (
        "response", True, "`MIN_TEXT_LENGTH`: `8` · default\n"
        "-# Shorter messages need clearly foreign words (Chinese/Japanese/Korean exempt).")


async def test_invalid_values_are_refused_and_change_nothing(flow_bot, fake_discord):
    before = flow_bot.revision
    low = await _config(fake_discord, 205, "MIN_TEXT_LENGTH", "0")
    assert (low.ephemeral, low.content) == (True, (
        "❌ Invalid value for `MIN_TEXT_LENGTH`: must be 1 or greater\n"
        "-# Shorter messages need clearly foreign words (Chinese/Japanese/Korean exempt)."))
    language = await _config(fake_discord, 205, "TARGET_LANGUAGE", "klingon")
    assert language.content == (
        "❌ Invalid value for `TARGET_LANGUAGE`: must be a language code like 'en', 'fr', 'ja' or 'zh-cn'\n"
        "-# Language messages are translated into (a code like en, ja, zh-cn).")
    assert cfg.MIN_TEXT_LENGTH == 8 and cfg.TARGET_LANGUAGE == "en"
    assert flow_bot.guild_config.overrides(111) == {}
    assert flow_bot.revision == before
    assert not any(line.startswith(("MIN_TEXT_LENGTH", "TARGET_LANGUAGE")) for line in _env_lines())


async def test_value_breaking_a_cross_setting_rule_is_refused(flow_bot, fake_discord):
    # flow_bot sets BATCH_WINDOW_SECONDS to 0.01, so a max batch age of 0.001 breaks config_problems()
    reply = await _config(fake_discord, 205, "MAX_BATCH_AGE_SECONDS", "0.001")
    assert reply.content == (
        "❌ Invalid value for `MAX_BATCH_AGE_SECONDS`: MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS\n"
        "-# Sends a busy channel's batch anyway once it's this many seconds old.")
    assert flow_bot.settings_for(111).MAX_BATCH_AGE_SECONDS == 30.0 and flow_bot.guild_config.overrides(111) == {}


async def test_valid_change_applies_to_this_server_only(flow_bot, fake_discord):
    before = flow_bot.revision
    reply = await _config(fake_discord, 205, "MIN_TEXT_LENGTH", " 12 ")
    assert (reply.kind, reply.ephemeral) == ("response", True)
    assert reply.content == "✅ `MIN_TEXT_LENGTH` updated to `12`." + SERVER_NOTE
    assert flow_bot.settings_for(111).MIN_TEXT_LENGTH == 12 and flow_bot.guild_config.overrides(111) == {"MIN_TEXT_LENGTH": "12"}
    assert cfg.MIN_TEXT_LENGTH == 8 and flow_bot.settings_for(222).MIN_TEXT_LENGTH == 8
    assert not any(line.startswith("MIN_TEXT_LENGTH") for line in _env_lines())
    assert flow_bot.revision == before  # MIN_TEXT_LENGTH has no invalidates_cache


async def test_invalidating_change_bumps_the_revision(flow_bot, fake_discord):
    before, other = flow_bot.revision_for(111), flow_bot.revision_for(222)
    reply = await _config(fake_discord, 205, "TARGET_LANGUAGE", "FR")
    assert reply.content == "✅ `TARGET_LANGUAGE` updated to `fr`." + SERVER_NOTE
    assert flow_bot.settings_for(111).TARGET_LANGUAGE == "fr"
    # the store keeps the raw text ('FR') while the bot holds the parsed value ('fr'), as .env does
    assert flow_bot.guild_config.overrides(111) == {"TARGET_LANGUAGE": "FR"}
    # a server change makes only that server's translations stale (contract v2, 3.4)
    assert flow_bot.revision_for(111) != before and flow_bot.revision_for(222) == other


async def test_bot_wide_change_of_a_server_setting_updates_cfg_and_env(flow_bot, fake_discord):
    reply = await _config(fake_discord, 100, "TARGET_LANGUAGE", "FR", scope="global")
    assert reply.content == "✅ `TARGET_LANGUAGE` updated to `fr`." + NOTE
    assert cfg.TARGET_LANGUAGE == "fr" and "TARGET_LANGUAGE='FR'" in _env_lines()
    assert flow_bot.guild_config.overrides(111) == {}


# --- /apikey ---

async def test_apikey_commands_refuse_non_owners(flow_bot, fake_discord, data_dir):
    channel = fake_discord.channels[3000]
    cases = [
        ("apikey add", {"url": "https://x.test/v1", "model": "m"}),
        ("apikey list", {}),
        ("apikey remove", {"name": "key1"}),
    ]
    for name, options in cases:
        interaction = fake_discord.interaction(fake_discord.member_of(111, 205), channel)
        await fake_discord.command(name, interaction, **options)
        assert (interaction.last.content, interaction.last.ephemeral) == ("Only the bot owner can manage API keys.", True)
    assert [key.name for key in flow_bot.keys.keys] == ["key1", "key2"]


async def test_apikey_add_refuses_a_bad_url_and_a_duplicate_name(flow_bot, fake_discord, data_dir):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    bad = await fake_discord.command("apikey add", fake_discord.interaction(owner, channel), url="ftp://x", model="m")
    assert (bad.last.content, bad.last.ephemeral) == ("❌ `url` must start with http:// or https://.", True)
    dup = await fake_discord.command("apikey add", fake_discord.interaction(owner, channel),
                                     url="https://x.test/v1", model="m", name="key1")
    assert dup.last.content == "❌ A key named `key1` already exists. Remove it first or pick another name."
    assert [key.name for key in flow_bot.keys.keys] == ["key1", "key2"]
    assert len(json.loads((data_dir / "api_keys.json").read_text())["keys"]) == 2


async def test_apikey_add_with_defaults_and_with_every_option(flow_bot, fake_discord, fake_model, data_dir):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    plain = await fake_discord.command("apikey add", fake_discord.interaction(owner, channel),
                                       url="https://example.test/v1/", model=" m1 ")
    assert (plain.last.content, plain.last.ephemeral) == (
        "✅ Added `key3`: `m1` at `example.test`, waiting 5s between calls.", True)
    added = flow_bot.keys.get("key3")
    assert (added.url, added.api_key, added.model, added.interval) == (
        "https://example.test/v1/chat/completions", "", "m1", 5.0)

    full = await fake_discord.command("apikey add", fake_discord.interaction(owner, channel), url="http://localhost:8080",
                                      model=" m2 ", key="  sk-abcd1234  ", interval=2.5, name="  spare ")
    assert full.last.content == "✅ Added `spare`: `m2` at `localhost:8080`, waiting 2.5s between calls."
    spare = flow_bot.keys.get("spare")
    assert (spare.url, spare.api_key, spare.model, spare.interval) == (
        "http://localhost:8080/chat/completions", "sk-abcd1234", "m2", 2.5)

    saved = json.loads((data_dir / "api_keys.json").read_text())["keys"]
    # pinned as-is: key1 and key2 are saved with the URL and interval the fixture gave them in memory
    # (fake server, interval 0.0), not with the values in the file
    assert saved[:2] == [
        {"name": "key1", "url": fake_model.endpoint, "api_key": "test-key-1", "model": "test-model", "interval": 0.0},
        {"name": "key2", "url": fake_model.endpoint, "api_key": "test-key-2", "model": "test-model", "interval": 0.0},
    ]
    assert saved[2:] == [
        {"name": "key3", "url": "https://example.test/v1/chat/completions", "api_key": "", "model": "m1", "interval": 5.0},
        {"name": "spare", "url": "http://localhost:8080/chat/completions", "api_key": "sk-abcd1234", "model": "m2",
         "interval": 2.5},
    ]


async def test_apikey_list_without_keys(flow_bot, fake_discord, data_dir):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    first = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key1")
    assert first.last.content == "✅ Removed `key1`."
    last = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key2")
    assert last.last.content == "✅ Removed `key2`.\n-# No keys left: nothing is translated until you add one; messages sent meanwhile are skipped."

    empty = await fake_discord.command("apikey list", fake_discord.interaction(owner, channel))
    assert (empty.last.content, empty.last.ephemeral) == ("No API keys yet. Add one with `/apikey add`.", True)
    assert json.loads((data_dir / "api_keys.json").read_text()) == {"keys": []}


async def test_apikey_list_shows_every_key_as_an_embed(flow_bot, fake_discord, fake_model):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    key2 = flow_bot.keys.get("key2")
    key2.calls, key2.failures, key2.last_error = 5, 2, "HTTP 429"
    await fake_discord.command("apikey add", fake_discord.interaction(owner, channel),
                               url=fake_model.url, model="local", name="free", interval=1)

    listing = await fake_discord.command("apikey list", fake_discord.interaction(owner, channel))
    embed = listing.last.embed
    port = fake_model.port
    assert (listing.last.kind, listing.last.ephemeral, listing.last.content) == ("response", True, None)
    assert embed.title == "API keys"
    assert embed.colour == discord.Color.blurple()
    assert [(f.name, f.value, f.inline) for f in embed.fields] == [
        ("key1 — ready", f"`test-model` at `127.0.0.1:{port}`\nKey `…ey-1` · waits 0s\nCalls: 0 · failures: 0", False),
        ("key2 — ready", f"`test-model` at `127.0.0.1:{port}`\nKey `…ey-2` · waits 0s\n"
                         "Calls: 5 · failures: 2\nLast error: HTTP 429", False),
        ("free — ready", f"`local` at `127.0.0.1:{port}`\nNo key · waits 1s\nCalls: 0 · failures: 0", False),
    ]
    assert embed.footer.text == "Calls start at least 0s apart across all keys · counters reset on restart"


async def test_apikey_remove_existing_unknown_and_last(flow_bot, fake_discord, data_dir):
    owner, channel = fake_discord.member_of(111, 100), fake_discord.channels[3000]
    one = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key1")
    assert (one.last.content, one.last.ephemeral) == ("✅ Removed `key1`.", True)
    unknown = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="nope")
    assert unknown.last.content == "There's no key named `nope`."
    # pinned as-is: removal is case-sensitive, while the autocomplete below is not
    wrong_case = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="KEY2")
    assert wrong_case.last.content == "There's no key named `KEY2`."
    last = await fake_discord.command("apikey remove", fake_discord.interaction(owner, channel), name="key2")
    assert last.last.content == "✅ Removed `key2`.\n-# No keys left: nothing is translated until you add one; messages sent meanwhile are skipped."
    assert json.loads((data_dir / "api_keys.json").read_text()) == {"keys": []}


async def test_apikey_remove_autocomplete_is_case_insensitive_and_capped_at_25(flow_bot, fake_discord):
    interaction = fake_discord.interaction(fake_discord.member_of(111, 100), fake_discord.channels[3000])
    choices = await fake_discord.autocomplete("apikey remove", "name", interaction, "KEY")
    assert [(c.name, c.value) for c in choices] == [("key1", "key1"), ("key2", "key2")]
    choices = await fake_discord.autocomplete("apikey remove", "name", interaction, "2")
    assert [c.value for c in choices] == ["key2"]

    flow_bot.keys.keys.extend(ApiKey(f"bulk{n:02d}", "http://127.0.0.1:9/v1/chat/completions", "k", "m") for n in range(30))
    choices = await fake_discord.autocomplete("apikey remove", "name", interaction, "BULK")
    assert [c.value for c in choices] == [f"bulk{n:02d}" for n in range(25)]
    choices = await fake_discord.autocomplete("apikey remove", "name", interaction, "")
    assert [c.value for c in choices] == ["key1", "key2"] + [f"bulk{n:02d}" for n in range(23)]
