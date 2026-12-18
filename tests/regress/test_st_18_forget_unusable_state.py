"""BH-ST-18 (decisions W3-4, W3-5): a server the bot left, a deleted channel or thread and expired mutes are forgotten."""
import json
import time
import types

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


async def test_startup_deletes_servers_the_bot_left_and_expired_mutes(flow_bot, fake_discord, monkeypatch):
    monkeypatch.setattr(TranslateBot, "guilds", property(lambda self: [fake_discord.guilds[111]]))
    flow_bot.mute.mutes[111][5] = time.time() - 1  # ran out while the bot was off
    await _event(flow_bot, "ready")
    assert 5 not in flow_bot.mute.mutes[111] and 203 in flow_bot.mute.mutes[111]
    for store in (flow_bot.auth, flow_bot.auto_translate, flow_bot.glossary, flow_bot.mute, flow_bot.guild_config):
        assert store.known_guilds() <= {111}, type(store).__name__


async def test_startup_keeps_everything_when_the_bot_reports_no_servers(flow_bot):
    await _event(flow_bot, "ready")
    assert flow_bot.auth.known_guilds() == {111, 222}
