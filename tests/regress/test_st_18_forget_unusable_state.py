"""BH-ST-18 (decisions W3-4, W3-5): a server the bot left, a deleted channel or thread and expired mutes are forgotten."""
import json
import time
import types

from translatebot.bot import forget
from translatebot.bot.core import TranslateBot


def _stored(data_dir, filename):
    return json.loads((data_dir / filename).read_text())


async def _event(bot, name, *args):
    """Run the listeners registered for a Discord event (the offline bot has no event loop to dispatch through)."""
    listeners = bot.extra_events[f"on_{name}"]
    assert listeners, name
    for listener in listeners:
        await listener(*args)


async def test_leaving_a_server_deletes_all_its_data(flow_bot, fake_discord, data_dir):
    flow_bot.stats.record_translation(222, "de")
    flow_bot.mute.mute(222, 7, None)
    flow_bot.guild_config.set(222, "TARGET_LANGUAGE", "fr")
    await _event(flow_bot, "guild_remove", fake_discord.guilds[222])
    for store in (flow_bot.auth, flow_bot.auto_translate, flow_bot.glossary, flow_bot.mute, flow_bot.stats,
                  flow_bot.guild_config):
        assert 222 not in store.known_guilds(), type(store).__name__
        assert 111 in store.known_guilds() or store is flow_bot.guild_config  # the other server is untouched
    assert _stored(data_dir, "authorized_servers.json") == {"authorized_guild_ids": [111]}
    assert "222" not in _stored(data_dir, "glossary.json") and "222" not in _stored(data_dir, "auto_translate.json")


async def test_a_deleted_channel_loses_its_settings(flow_bot, fake_discord, data_dir):
    flow_bot.guild_config.set(111, "LOG_CHANNEL_ID", "3001")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3000")
    await _event(flow_bot, "guild_channel_delete", fake_discord.channels[3001])
    assert flow_bot.auto_translate.settings(111)[1] == [(3002, False)]
    assert "LOG_CHANNEL_ID" not in flow_bot.guild_config.overrides(111)
    assert flow_bot.guild_config.overrides(111)["TRANSLATIONS_CHANNEL_ID"] == "3000"  # another channel: kept
    await _event(flow_bot, "guild_channel_delete", types.SimpleNamespace(id=3003, guild=fake_discord.guilds[111]))
    assert flow_bot.auto_translate.excluded_channels(111) == []
    assert _stored(data_dir, "auto_translate.json")["111"]["channels"] == {"3002": False}


async def test_a_deleted_thread_loses_its_override(flow_bot, data_dir):
    flow_bot.auto_translate.set_channel(111, 3500, False)
    await _event(flow_bot, "raw_thread_delete", types.SimpleNamespace(guild_id=111, thread_id=3500, parent_id=3000))
    assert 3500 not in dict(flow_bot.auto_translate.settings(111)[1])


DAY = 86400


async def test_a_deleted_translations_channel_also_ends_dedicated_mode(flow_bot, fake_discord):
    flow_bot.guild_config.set(111, "OUTPUT_MODE", "dedicated_channel")
    flow_bot.guild_config.set(111, "TRANSLATIONS_CHANNEL_ID", "3001")
    await _event(flow_bot, "guild_channel_delete", fake_discord.channels[3001])
    assert flow_bot.guild_config.overrides(111) == {}
    assert flow_bot.settings_for(111).OUTPUT_MODE == "same_channel"


def _only_in(monkeypatch, fake_discord, *guild_ids):
    monkeypatch.setattr(TranslateBot, "guilds", property(lambda self: [fake_discord.guilds[g] for g in guild_ids]))


async def test_startup_marks_a_missing_server_and_deletes_it_a_week_later(flow_bot, fake_discord, monkeypatch, data_dir):
    _only_in(monkeypatch, fake_discord, 111)
    now = time.time()
    forget.forget_stale(flow_bot, now)
    assert 222 in flow_bot.auth.known_guilds() and 222 in flow_bot.glossary.known_guilds()  # nothing deleted yet
    assert set(flow_bot.missing_guilds.since) == {222, 333}  # the ones stored but not joined
    assert set(_stored(data_dir, "missing_guilds.json")) == {"222", "333"}
    forget.forget_stale(flow_bot, now + 6 * DAY)
    assert 222 in flow_bot.auth.known_guilds()
    forget.forget_stale(flow_bot, now + 7 * DAY + 1)
    for store in (flow_bot.auth, flow_bot.auto_translate, flow_bot.glossary, flow_bot.mute, flow_bot.guild_config):
        assert store.known_guilds() <= {111}, type(store).__name__
    assert 222 not in flow_bot.missing_guilds.since


async def test_a_server_that_shows_up_again_is_unmarked(flow_bot, fake_discord, monkeypatch):
    _only_in(monkeypatch, fake_discord, 111)
    now = time.time()
    forget.forget_stale(flow_bot, now)
    assert 222 in flow_bot.missing_guilds.since
    _only_in(monkeypatch, fake_discord, 111, 222)
    forget.forget_stale(flow_bot, now + 3 * DAY)
    assert 222 not in flow_bot.missing_guilds.since
    _only_in(monkeypatch, fake_discord, 111)
    forget.forget_stale(flow_bot, now + 9 * DAY)  # missing again: the clock starts over
    assert 222 in flow_bot.auth.known_guilds() and flow_bot.missing_guilds.since[222] == now + 9 * DAY


async def test_a_real_leave_deletes_at_once_and_clears_the_mark(flow_bot, fake_discord, monkeypatch):
    _only_in(monkeypatch, fake_discord, 111)
    forget.forget_stale(flow_bot, time.time())
    await _event(flow_bot, "guild_remove", fake_discord.guilds[222])
    assert 222 not in flow_bot.auth.known_guilds() and 222 not in flow_bot.missing_guilds.since


async def test_startup_drops_expired_mutes(flow_bot, fake_discord, monkeypatch):
    _only_in(monkeypatch, fake_discord, 111)
    flow_bot.mute.mutes[111][5] = time.time() - 1  # ran out while the bot was off
    await _event(flow_bot, "ready")
    assert 5 not in flow_bot.mute.mutes[111] and 203 in flow_bot.mute.mutes[111]


async def test_startup_keeps_everything_when_the_bot_reports_no_servers(flow_bot):
    await _event(flow_bot, "ready")
    assert flow_bot.auth.known_guilds() == {111, 222} and flow_bot.missing_guilds.since == {}
