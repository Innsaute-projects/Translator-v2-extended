"""BH-ST-6 (decision W2): every store skips just the bad entry, at the level where it is bad."""
import json

from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore
from translatebot.stores.usage import AskConfigStore, StatsStore


def _write(data_dir, name, content):
    (data_dir / name).write_text(json.dumps(content), encoding="utf-8")


def test_a_bad_channel_override_drops_only_that_channel(data_dir):
    _write(data_dir, "auto_translate.json", {"111": {"enabled": False, "channels": {"1": True, "x": True, "2": "no"}}})
    assert AutoTranslateStore().guilds == {111: {"enabled": False, "channels": {1: True}}}


def test_a_bad_mute_drops_only_that_user(data_dir):
    _write(data_dir, "translate_mute.json", {"111": {"1": None, "2": "soon", "x": 5.0, "3": 9.5}})
    assert MuteStore().mutes == {111: {1: None, 3: 9.5}}


def test_a_bad_glossary_term_drops_only_that_term(data_dir):
    _write(data_dir, "glossary.json", {"111": ["a", 5, "b"], "222": "not a list"})
    assert GlossaryStore().guilds == {111: ["a", "b"]}


def test_a_bad_authorized_id_drops_only_that_id(data_dir):
    _write(data_dir, "authorized_servers.json", {"authorized_guild_ids": [111, "x", "222"]})
    assert GuildAuthStore().guild_ids == {111, 222}


def test_a_bad_stats_entry_drops_only_that_guild(data_dir):
    good = {"total": 1, "by_language": {"ja": 1}, "since": None}
    _write(data_dir, "stats.json", {"111": good, "222": {"total": "1"}, "333": {"by_language": {"ja": "x"}}, "x": {}})
    assert StatsStore().guilds == {111: good}


def test_a_bad_ask_field_falls_back_to_its_default_and_keeps_the_rest(data_dir):
    _write(data_dir, "ask_config.json", {"system_prompt": "p", "allowed_user_ids": [201, "x"], "usage_count": "many",
                                         "user_system_prompts": {"201": "mine", "x": "bad"}, "system_user_ids": 7})
    store = AskConfigStore()
    assert (store.system_prompt, store.allowed_user_ids, store.usage_count) == ("p", {201}, 0)
    assert (store.user_system_prompts, store.system_user_ids) == ({201: "mine"}, set())
