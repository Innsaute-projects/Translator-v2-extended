"""Task 26 (multi-server M1): setting scopes, GuildConfigStore, GuildSettings snapshots, the bot's accessors, and the
static ban on reading server/guild settings from `cfg` outside the settings code."""
import json
import logging
import re
import types
from pathlib import Path

import pytest

from translatebot.config import SETTINGS, GuildSettings, cfg
from translatebot.stores.guild_config import GuildConfigStore

ROOT = Path(__file__).resolve().parents[2]
GERMAN = "Guten Morgen, wie geht es euch allen heute?"


def _write_config(data_dir, guilds, migrated=True):
    (data_dir / "guild_config.json").write_text(json.dumps({"migrated_env": migrated, "guilds": guilds}), encoding="utf-8")


# --- Setting.scope ---

def test_scopes_follow_the_contract_and_replace_owner_only():
    by_scope = {scope: [key for key, s in SETTINGS.items() if s.scope == scope] for scope in ("server", "guild", "global")}
    assert by_scope["global"] == ["API_CALL_INTERVAL_SECONDS", "ASK_DAILY_LIMIT", "MAX_CONTEXT_TOKENS",
                                  "ENABLE_REASONING", "REASONING_EFFORT"]
    assert by_scope["server"] == ["OUTPUT_MODE", "TRANSLATIONS_CHANNEL_ID"]
    assert len(by_scope["guild"]) == 9 and sum(map(len, by_scope.values())) == len(SETTINGS)
    assert not any(hasattr(s, "owner_only") for s in SETTINGS.values())  # task 28: scope decides who may change it


def test_parse_raw_uses_the_default_for_missing_or_blank():
    assert SETTINGS["MIN_TEXT_LENGTH"].parse_raw(None) == 8
    assert SETTINGS["MIN_TEXT_LENGTH"].parse_raw("  ") == 8
    assert SETTINGS["FORCE_TRANSLATE_EMOJI"].parse_raw("") == ""  # blank is meaningful here: off
    with pytest.raises(ValueError):
        SETTINGS["MIN_TEXT_LENGTH"].parse_raw("zero")


# --- GuildConfigStore ---

def test_store_loads_the_fixture_and_resolves_per_server(data_dir):
    store = GuildConfigStore()
    assert store.migrated_env is True
    s333, s111, everyone = store.settings_for(333), store.settings_for(111), store.settings_for(None)
    assert (s333.TARGET_LANGUAGE, s333.OUTPUT_MODE, s333.TRANSLATIONS_CHANNEL_ID) == ("ja", "dedicated_channel", 3330001)
    assert s333.source("TARGET_LANGUAGE") == "server" and s333.source("MIN_TEXT_LENGTH") == "default"
    for snapshot in (s111, everyone):
        assert snapshot.TARGET_LANGUAGE == cfg.TARGET_LANGUAGE == "en"
        assert snapshot.OUTPUT_MODE == "same_channel" and snapshot.source("OUTPUT_MODE") == "default"
    assert store.overrides(333) == {"TARGET_LANGUAGE": "ja", "OUTPUT_MODE": "dedicated_channel",
                                    "TRANSLATIONS_CHANNEL_ID": "3330001"}
    assert store.overrides(111) == {}


def test_store_without_a_file_inherits_everything_and_writes_nothing(data_dir):
    (data_dir / "guild_config.json").unlink()
    store = GuildConfigStore()
    assert store.dump() == {"migrated_env": False, "guilds": {}}
    snapshot = store.settings_for(111)
    assert all(getattr(snapshot, key) == getattr(cfg, key) for key in SETTINGS)
    assert not (data_dir / "guild_config.json").exists()


def test_global_value_and_server_override_sources(data_dir):
    cfg.MIN_TEXT_LENGTH = 3
    _write_config(data_dir, {"111": {"MIN_TEXT_LENGTH": "5"}})
    store = GuildConfigStore()
    assert (store.settings_for(111).MIN_TEXT_LENGTH, store.settings_for(111).source("MIN_TEXT_LENGTH")) == (5, "server")
    assert (store.settings_for(222).MIN_TEXT_LENGTH, store.settings_for(222).source("MIN_TEXT_LENGTH")) == (3, "global")


def test_bad_entries_are_skipped_and_the_file_is_kept_as_bad(data_dir, caplog):
    _write_config(data_dir, {
        "111": {"TARGET_LANGUAGE": "de", "NO_SUCH_KEY": "1", "ASK_DAILY_LIMIT": "5", "MIN_TEXT_LENGTH": "zero",
                "BATCH_WINDOW_SECONDS": 7},
        "abc": {"TARGET_LANGUAGE": "fr"},
        "222": "not an object",
    })
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        store = GuildConfigStore()
    assert store.dump()["guilds"] == {"111": {"TARGET_LANGUAGE": "de"}}
    assert store.settings_for(111).ASK_DAILY_LIMIT == cfg.ASK_DAILY_LIMIT  # a global key is never overridden
    assert sum("Skipped a bad entry in guild_config.json" in m for m in caplog.messages) == 6
    assert list(data_dir.glob("guild_config.json.*.bad"))


def test_set_clear_and_save(data_dir):
    store = GuildConfigStore()
    store.set(111, "TARGET_LANGUAGE", "  fr ")
    store.set(111, "FORCE_TRANSLATE_EMOJI", "off")
    assert store.settings_for(111).TARGET_LANGUAGE == "fr" and store.settings_for(111).FORCE_TRANSLATE_EMOJI == ""
    saved = json.loads((data_dir / "guild_config.json").read_text(encoding="utf-8"))
    assert saved["guilds"]["111"] == {"TARGET_LANGUAGE": "fr", "FORCE_TRANSLATE_EMOJI": "off"}
    assert saved["migrated_env"] is True and "333" in saved["guilds"]
    assert store.clear(111, "TARGET_LANGUAGE") is True and store.clear(111, "TARGET_LANGUAGE") is False
    assert store.clear(111, "FORCE_TRANSLATE_EMOJI") is True
    assert "111" not in GuildConfigStore().dump()["guilds"]


@pytest.mark.parametrize(("key", "raw", "reason"), [
    ("TARGET_LANGUAGE", "klingon", "must be a language code"),
    ("ENABLE_REASONING", "false", "bot-wide"),
    ("NOT_A_SETTING", "1", "is not a setting"),
])
def test_set_refuses_and_changes_nothing(data_dir, key, raw, reason):
    store = GuildConfigStore()
    before = store.dump()
    with pytest.raises(ValueError, match=reason):
        store.set(111, key, raw)
    assert store.dump() == before == GuildConfigStore().dump()


# --- GuildSettings ---

def test_snapshot_is_read_only_and_does_not_follow_later_changes(data_dir):
    snapshot = GuildConfigStore().settings_for(111)
    cfg.TARGET_LANGUAGE = "fr"
    assert snapshot.TARGET_LANGUAGE == "en"
    with pytest.raises(AttributeError):
        snapshot.TARGET_LANGUAGE = "de"
    with pytest.raises(AttributeError):
        snapshot.NOT_A_SETTING
    assert isinstance(snapshot, GuildSettings)


# --- the bot's accessors ---

def test_bot_accessors_and_new_state(make_bot):
    bot = make_bot()
    assert bot.settings_for(333).TARGET_LANGUAGE == "ja" and bot.settings_for(111).TARGET_LANGUAGE == "en"
    assert bot.range_queue_by_guild == {} and bot.on_demand_cooldowns == {}
    assert bot.revision_for(111) == bot.revision_for(222) == bot.revision_for(None) == (0, 0)
    assert bot.settings_for(111).revision == (0, 0) and GuildConfigStore().settings_for(111).revision is None
    bot.bump_revision(222)  # only that server's part (contract v2, 3.4)
    bot.bump_revision()
    assert bot.revision == 1 and bot.revision_for(111) == (1, 0) and bot.revision_for(222) == (1, 1)


def test_claim_on_demand_charges_only_when_free(make_bot, monkeypatch):
    bot = make_bot()
    clock = types.SimpleNamespace(now=100.0)
    monkeypatch.setattr("translatebot.bot.core.time", types.SimpleNamespace(monotonic=lambda: clock.now))
    assert bot.claim_on_demand(201, 5.0) == 0.0 and bot.on_demand_cooldowns == {201: 100.0}
    clock.now = 102.0
    assert bot.claim_on_demand(201, 5.0) == pytest.approx(3.0) and bot.on_demand_cooldowns == {201: 100.0}
    assert bot.claim_on_demand(202, 5.0) == 0.0  # per user
    clock.now = 105.0
    assert bot.claim_on_demand(201, 5.0) == 0.0 and bot.on_demand_cooldowns[201] == 105.0


# --- overrides reach the pipeline (two servers) ---
# The override fixture is listed before flow_bot, so the file is in place when the bot loads its stores.

@pytest.fixture
def german_111(data_dir):
    _write_config(data_dir, {"111": {"TARGET_LANGUAGE": "de"}})


@pytest.fixture
def pirate_111(data_dir):
    _write_config(data_dir, {"111": {"TRANSLATION_NOTE_PERSONALITY": "pirate"}})


async def test_target_language_override_applies_to_its_server_only(german_111, flow_bot, fake_discord, fake_model):
    assert flow_bot.settings_for(111).TARGET_LANGUAGE == "de"
    fake_model.translations("Good morning, how are you all today?", source="de")
    alpha, beta = fake_discord.channels[3000], fake_discord.channels[4001]
    await fake_discord.say(alpha, fake_discord.member_of(111, 206), GERMAN)  # already in 111's language
    await fake_discord.say(beta, fake_discord.member_of(222, 205), GERMAN)
    await fake_discord.until(lambda: beta.sent)
    await fake_discord.settle()
    assert alpha.sent == [] and len(fake_model.requests) == 1
    assert "transcript into English (en)." in fake_model.requests[0].system


async def test_personality_override_reaches_the_prompt_of_its_server_only(pirate_111, flow_bot, fake_discord, fake_model):
    assert flow_bot.settings_for(111).TRANSLATION_NOTE_PERSONALITY == "pirate"
    for channel, guild, reactor in ((fake_discord.channels[3002], 111, 205), (fake_discord.channels[4001], 222, 201)):
        fake_model.reply_json({"translation": "Good morning", "source_language": "de"})
        message = fake_discord.message(channel, fake_discord.member_of(guild, 206), GERMAN)
        await fake_discord.react(message, fake_discord.member_of(guild, reactor))  # one user per server: D4
    systems = [r.system for r in fake_model.requests]
    assert len(systems) == 2 and "in a pirate tone" in systems[0] and "pirate" not in systems[1]


# --- one snapshot per operation: a server change mid-operation never splits it ---

def _stubbed_world(make_bot, fake_discord):
    """The bot on the fake world (no dispatcher running); the model is a stub that records each system prompt."""
    bot = fake_discord.attach(make_bot())
    systems = []

    async def complete(messages, temperature, key=None):
        systems.append(messages[0]["content"])
        payload = json.loads(messages[-1]["content"])
        if "channels" in payload:
            items = [e for channel in payload["channels"] for e in channel["transcript"] if "id" in e]
            return json.dumps({"translations": [{"id": i["id"], "translation": "Good morning", "source_language": "de"}
                                                for i in items]})
        return json.dumps({"translation": "Good morning", "source_language": "de"})
    bot.api.complete = complete
    return bot, systems


def _change_111(bot):
    """What /config set does for a server: store the override, then mark its cache stale."""
    bot.guild_config.set(111, "TARGET_LANGUAGE", "ja")
    bot.guild_config.set(111, "TRANSLATION_NOTE_PERSONALITY", "pirate")
    bot.bump_revision(111)


async def test_a_change_between_flush_and_dispatch_does_not_split_the_batch(make_bot, fake_discord):
    bot, systems = _stubbed_world(make_bot, fake_discord)
    channel = fake_discord.channels[3000]
    message = await fake_discord.say(channel, fake_discord.member_of(111, 206), GERMAN)
    window = bot._batches[channel.id].task
    await bot._flush(channel.id)
    window.cancel()
    flushed = bot._queue[0][0].settings.revision
    _change_111(bot)
    await bot._translate_queued(bot.keys.keys[0], bot._take_packed())
    assert len(systems) == 1 and "transcript into English (en)." in systems[0] and "pirate" not in systems[0]
    assert bot.cache.get(message, "en", flushed) is not None and bot.cache.get(message, "ja", bot.revision_for(111)) is None
    assert channel.sent[-1].embed.author.name.endswith("(de → en)")


async def test_a_change_during_a_reaction_does_not_split_it(make_bot, fake_discord):
    bot, systems = _stubbed_world(make_bot, fake_discord)
    channel = fake_discord.channels[3002]
    message = fake_discord.message(channel, fake_discord.member_of(111, 206), GERMAN)
    started = bot.settings_for(111).revision
    fetch = channel.fetch_message

    async def fetch_then_change(message_id):  # the change lands while the reaction awaits Discord
        found = await fetch(message_id)
        _change_111(bot)
        return found
    channel.fetch_message = fetch_then_change
    await fake_discord.react(message, fake_discord.member_of(111, 205))
    assert len(systems) == 1 and "message into English (en) at" in systems[0] and "pirate" not in systems[0]
    assert bot._reaction_translated[message.id][0] == started != bot.revision_for(111)
    assert bot.cache.get(message, "en", started) is not None
    assert channel.sent[-1].embed.author.name.endswith("(de → en)")


# --- static ban ---

def test_server_and_guild_settings_are_not_read_from_cfg_outside_the_settings_code():
    keys = [key for key, s in SETTINGS.items() if s.scope in ("server", "guild")]
    pattern = re.compile(r"\bcfg\.(" + "|".join(keys) + r")\b")
    exempt = {"translatebot/config.py", "translatebot/stores/guild_config.py"}
    hits = []
    for path in sorted(ROOT.glob("translatebot/**/*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if relative in exempt:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{relative}:{number}: {line.strip()}")
    assert hits == []


# --- the check-scope probes of this task run cleanly (tests/diff/probes_multi.py) ---

def _multi_probes():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_probes_multi", ROOT / "tests" / "diff" / "probes_multi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROBES


@pytest.mark.parametrize("area", sorted(_multi_probes()))
def test_multi_probe_runs(area, make_bot):
    import importlib
    where = {name: module for module, names in json.loads((ROOT / "tests" / "seams" / "module_map.json").read_text()).items()
             for name in names}

    def ns(name):
        return getattr(importlib.import_module(where[name]), name)
    ns.build_bot = make_bot
    ns.run = __import__("asyncio").run
    value = _multi_probes()[area](ns)
    assert "RAISES" not in repr(value) and "Error" not in repr(value), repr(value)[:2000]
    assert value
