"""Task 27 (multi-server M2a): server-scope keys, the revision per server, the translations channel per server (A2),
the one-time .env migration (3.8, A1) and IGNORED_USER_IDS on every path of the pipeline (D3). Each test runs two
servers, 111 and 222. Log routing (BH-BT-3) and the on-demand cooldown (D4) are in tests/regress/test_bt_3_*, _9_*."""
import asyncio
import json
import logging

import pytest

from fakes import http_error
from fakes.model import echo_translator
from translatebot.config import cfg

GERMAN = "Guten Morgen, wie geht es euch allen heute? Ich hoffe, ihr habt gut geschlafen."
GERMAN_2 = "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt, aber es klingt gut."
GERMAN_3 = "Wir treffen uns morgen um acht Uhr am Bahnhof, bitte seid alle pünktlich da."
ALERT = "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's fixed."


def _dedicated(bot, guild_id, channel_id):
    bot.guild_config.set(guild_id, "OUTPUT_MODE", "dedicated_channel")
    bot.guild_config.set(guild_id, "TRANSLATIONS_CHANNEL_ID", str(channel_id))


def _texts(channel):
    return [post.embed.description for post in channel.sent]


# --- 3.3: `server` keys are the server's override, else the built-in default ---

def test_server_keys_never_inherit_the_global_value(make_bot):
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3002  # .env: migration input only
    bot = make_bot()
    _dedicated(bot, 222, 4000)
    s111, s222 = bot.settings_for(111), bot.settings_for(222)
    assert (s111.OUTPUT_MODE, s111.TRANSLATIONS_CHANNEL_ID, s111.source("OUTPUT_MODE")) == ("same_channel", None, "default")
    assert (s222.OUTPUT_MODE, s222.TRANSLATIONS_CHANNEL_ID, s222.source("OUTPUT_MODE")) == ("dedicated_channel", 4000, "server")


# --- 3.4: revision per server (BH-BT-8, BH-ST-15) ---

async def test_a_change_in_one_server_makes_only_its_own_cache_stale(flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    m111 = fake_discord.message(fake_discord.channels[3002], fake_discord.member_of(111, 206), GERMAN)
    m222 = fake_discord.message(fake_discord.channels[4000], fake_discord.member_of(222, 206), GERMAN_2)
    for message, guild_id in ((m111, 111), (m222, 222)):
        await flow_bot.translate_message(message, "en", flow_bot.settings_for(guild_id))
    flow_bot.bump_revision(222)
    assert flow_bot.cache.get(m111, "en", flow_bot.revision_for(111)) is not None
    assert flow_bot.cache.get(m222, "en", flow_bot.revision_for(222)) is None
    flow_bot.bump_revision()  # a bot-wide change: every server
    assert flow_bot.cache.get(m111, "en", flow_bot.revision_for(111)) is None


# --- A2: the translations channel belongs to its server; unusable means the source channel, plus an alert ---

async def test_a_missing_translations_channel_falls_back_in_its_own_server_only(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    _dedicated(flow_bot, 111, 123)  # unknown channel
    shared = fake_discord.text_channel(fake_discord.guilds[222], 4950, "translations")
    _dedicated(flow_bot, 222, 4950)
    fake_model.handler = echo_translator("EN: ")
    alpha, beta = fake_discord.channels[3001], fake_discord.channels[4001]
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.settle()
    assert _texts(alpha) == ["EN: " + GERMAN] and _texts(log) == [ALERT]
    assert _texts(shared) == ["EN: " + GERMAN_2] and beta.sent == []


async def test_a_translations_channel_of_another_server_is_not_used(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    _dedicated(flow_bot, 222, 3002)  # a channel of 111
    fake_model.handler = echo_translator("EN: ")
    beta = fake_discord.channels[4001]
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)
    await fake_discord.settle()
    assert _texts(beta) == ["EN: " + GERMAN] and fake_discord.channels[3002].sent == []
    assert _texts(log) == [ALERT]


async def test_each_server_is_alerted_about_its_own_missing_channel(flow_bot, fake_discord, fake_model):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    own_log = fake_discord.text_channel(fake_discord.guilds[222], 4900, "bot-log")
    flow_bot.guild_config.set(222, "LOG_CHANNEL_ID", "4900")
    _dedicated(flow_bot, 111, 123)
    _dedicated(flow_bot, 222, 123)  # the same unknown id: still one alert per server
    fake_model.handler = echo_translator("EN: ")
    for channel_id, guild_id in ((3001, 111), (4001, 222), (3001, 111)):
        await fake_discord.say(fake_discord.channels[channel_id], fake_discord.member_of(guild_id, 206), GERMAN)
        await fake_discord.settle()
    assert _texts(log) == [ALERT] and _texts(own_log) == [ALERT]


# --- 3.8 and A1: the one-time .env migration ---

@pytest.fixture
def unmigrated(data_dir):
    (data_dir / "guild_config.json").write_text(json.dumps({"migrated_env": False, "guilds": {}}), encoding="utf-8")
    return data_dir


async def test_the_env_translations_channel_moves_to_its_own_server_once(unmigrated, flow_bot):
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 3002
    await flow_bot.on_ready()
    migrated = {"OUTPUT_MODE": "dedicated_channel", "TRANSLATIONS_CHANNEL_ID": "3002"}
    assert flow_bot.guild_config.overrides(111) == migrated and flow_bot.guild_config.overrides(222) == {}
    assert flow_bot.settings_for(222).OUTPUT_MODE == "same_channel"
    saved = json.loads((unmigrated / "guild_config.json").read_text(encoding="utf-8"))
    assert saved == {"migrated_env": True, "guilds": {"111": migrated}}
    flow_bot.guild_config.clear(111, "OUTPUT_MODE")
    await flow_bot.on_ready()  # a reconnect does not migrate again
    assert flow_bot.guild_config.overrides(111) == {"TRANSLATIONS_CHANNEL_ID": "3002"}


async def test_an_unresolvable_env_translations_channel_migrates_nothing(unmigrated, flow_bot, caplog):
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 123
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        await flow_bot.on_ready()
    assert flow_bot.guild_config.overrides(111) == {} and flow_bot.guild_config.overrides(222) == {}
    assert flow_bot.guild_config.migrated_env
    assert "Migration: translations channel 123 not found; no server gets a dedicated channel." in caplog.messages


async def test_watched_channels_become_auto_translate_state(unmigrated, flow_bot, set_constant, caplog):
    set_constant("WATCHED_CHANNEL_IDS", {3001, 3002, 9999})
    store = flow_bot.auto_translate
    store.set_channel(111, 3000, True)  # on, but not watched: it was never translated
    with caplog.at_level(logging.INFO, logger="translate_bot"):
        await flow_bot.on_ready()
        assert store.settings(111) == (False, [(3000, False), (3001, True), (3002, False)])
        assert store.settings(222) == (False, [(4001, True)])  # no listed channel: unchanged, and it applies now
        assert "Migration: channel 9999 not found; skipped." in caplog.messages
        await flow_bot.on_ready()
        await flow_bot.on_ready()
    ignored = "WATCHED_CHANNEL_IDS is set in .env but ignored: use /autotranslate channel instead."
    assert caplog.messages.count(ignored) == 1


async def test_an_uncached_thread_under_a_watched_channel_stays_on(unmigrated, flow_bot, fake_discord, set_constant):
    set_constant("WATCHED_CHANNEL_IDS", {3001, 4001})
    fake_discord.thread(fake_discord.channels[3001], 3150, archived=True)  # not cached: only fetch_channel finds it
    fake_discord.thread(fake_discord.channels[3000], 3160, archived=True)  # under an unwatched channel
    flow_bot.auto_translate.set_channel(111, 3150, True)
    flow_bot.auto_translate.set_channel(111, 3160, True)
    await flow_bot.on_ready()
    assert flow_bot.auto_translate.settings(111) == (False, [(3001, True), (3002, False), (3150, True), (3160, False)])
    assert flow_bot.auto_translate.settings(222) == (False, [(4001, True)])


def test_the_migration_retries_for_about_thirty_seconds(make_bot):
    assert sum(make_bot()._MIGRATION_RETRY_DELAYS) == 30.0


async def test_a_channel_that_keeps_failing_is_given_up_and_the_rest_migrates(unmigrated, flow_bot, fake_discord,
                                                                               fake_model, set_constant, monkeypatch):
    log = fake_discord.text_channel(fake_discord.guilds[111], 3900, "bot-log")
    cfg.LOG_CHANNEL_ID = 3900
    set_constant("WATCHED_CHANNEL_IDS", {3001, 3150, 3160})
    cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = "dedicated_channel", 4001
    fake_discord.thread(fake_discord.channels[3001], 3150, archived=True)  # Discord keeps failing on this one
    fake_discord.thread(fake_discord.channels[3001], 3160, archived=True)  # fails once, then resolves
    fake_discord.guilds[222].unavailable = True  # until the first retry
    monkeypatch.setattr(flow_bot, "_MIGRATION_RETRY_DELAYS", (0.01, 0.01, 0.01))
    real_fetch, calls = flow_bot.fetch_channel, []

    async def flaky_fetch(channel_id):
        calls.append(channel_id)
        if calls.count(3150) == 2:  # the first retry: guild 222 is back
            fake_discord.guilds[222].unavailable = False
        if channel_id == 3150 or calls.count(3160) == 1 and channel_id == 3160:
            raise http_error(503)
        return await real_fetch(channel_id)
    monkeypatch.setattr(flow_bot, "fetch_channel", flaky_fetch)
    await flow_bot.on_ready()
    assert calls.count(3150) == 4  # the first try and three retries
    assert flow_bot.guild_config.migrated_env
    assert flow_bot.auto_translate.settings(111) == (False, [(3001, True), (3002, False), (3160, True)])
    assert flow_bot.guild_config.overrides(222) == {"OUTPUT_MODE": "dedicated_channel", "TRANSLATIONS_CHANNEL_ID": "4001"}
    assert _texts(log) == ["⚠️ The settings migration skipped these channels: <#3150>. Discord couldn't find them "
                           "in time. Set them again with `/autotranslate` or `/config`."]
    fake_model.handler = echo_translator("EN: ")
    alpha = fake_discord.channels[3001]
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)  # the paths are open
    await fake_discord.settle()
    assert _texts(alpha) == ["EN: " + GERMAN]


async def test_a_second_on_ready_during_the_migration_does_nothing(unmigrated, flow_bot, fake_discord, set_constant,
                                                                   monkeypatch):
    set_constant("WATCHED_CHANNEL_IDS", {3150})
    fake_discord.thread(fake_discord.channels[3001], 3150, archived=True)
    real_fetch, calls, gate = flow_bot.fetch_channel, [], asyncio.Event()

    async def slow_fetch(channel_id):
        calls.append(channel_id)
        await gate.wait()
        return await real_fetch(channel_id)
    monkeypatch.setattr(flow_bot, "fetch_channel", slow_fetch)
    first = asyncio.create_task(flow_bot.on_ready())
    await fake_discord.until(lambda: calls)
    await flow_bot.on_ready()  # a reconnect while the first migration waits on Discord
    assert calls == [3150] and not flow_bot.guild_config.migrated_env
    gate.set()
    await first
    await flow_bot.on_ready()
    assert calls == [3150] and flow_bot.guild_config.migrated_env


async def test_nothing_is_translated_before_the_migration(unmigrated, flow_bot, fake_discord, fake_model):
    fake_model.handler = echo_translator("EN: ")
    alpha, beta = fake_discord.channels[3001], fake_discord.channels[4001]
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.react(fake_discord.message(beta, fake_discord.member_of(222, 206), GERMAN_2),
                             fake_discord.member_of(222, 205))
    await fake_discord.settle()
    assert fake_model.requests == [] and alpha.sent == [] and beta.sent == []
    await flow_bot.on_ready()
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.settle()
    assert _texts(alpha) == ["EN: " + GERMAN]


async def test_nothing_is_watched_any_more(flow_bot, fake_discord, fake_model, set_constant):
    """A1: WATCHED_CHANNEL_IDS filters nothing; the auto-translate switches decide alone."""
    set_constant("WATCHED_CHANNEL_IDS", {3001})
    fake_model.handler = echo_translator("EN: ")
    general, beta = fake_discord.channels[3000], fake_discord.channels[4001]
    await fake_discord.say(general, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN_2)
    await fake_discord.settle()
    assert _texts(general) == ["EN: " + GERMAN] and _texts(beta) == ["EN: " + GERMAN_2]


# --- D3: IGNORED_USER_IDS are never translated (auto, edit, reaction, menu) ---

async def test_ignored_users_are_never_translated(flow_bot, fake_discord, fake_model, set_constant):
    fake_model.handler = echo_translator("EN: ")
    alpha, off, beta = fake_discord.channels[3001], fake_discord.channels[3002], fake_discord.channels[4001]
    translated = await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)
    await fake_discord.until(lambda: alpha.sent)
    await fake_discord.settle()
    set_constant("IGNORED_USER_IDS", {206})
    calls = len(fake_model.requests)
    await fake_discord.edit(translated, GERMAN_2)  # edit
    await fake_discord.say(beta, fake_discord.member_of(222, 206), GERMAN)  # auto
    await fake_discord.react(fake_discord.message(off, fake_discord.member_of(111, 206), GERMAN_3),
                             fake_discord.member_of(111, 205))  # reaction
    menu = fake_discord.interaction(fake_discord.member_of(222, 201), beta)
    await fake_discord.context_menu("Translate", menu, fake_discord.message(beta, fake_discord.member_of(222, 206), GERMAN))
    await fake_discord.settle()
    assert len(fake_model.requests) == calls and len(alpha.sent) == 1 and off.sent == [] and beta.sent == []
    assert [(s.kind, s.content, s.ephemeral) for s in menu.sent] == [
        ("response", "❌ I don't translate messages from this user.", True)]
