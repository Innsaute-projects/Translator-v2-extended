"""BH-ST-6 (decision W2, review round 1): a bad entry is the smallest piece with its own meaning, and only it is dropped."""
import json

import pytest

from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore
from translatebot.stores.usage import AskConfigStore, StatsStore


def _write(data_dir, name, content):
    (data_dir / name).write_text(json.dumps(content), encoding="utf-8")


def test_a_bad_channel_override_drops_only_that_override(data_dir):
    _write(data_dir, "auto_translate.json", {"111": {"enabled": False, "channels": {"1": False, "x": True, "2": "no"}}})
    assert AutoTranslateStore().guilds == {111: {"enabled": False, "channels": {1: False}, "excluded": set()}}


def test_a_bad_enabled_falls_back_to_on_and_keeps_the_channel_overrides(data_dir):
    _write(data_dir, "auto_translate.json", {"111": {"enabled": "no", "channels": {"1": False}}})
    assert AutoTranslateStore().guilds == {111: {"enabled": True, "channels": {1: False}, "excluded": set()}}


def test_bad_channels_drop_only_the_overrides(data_dir):
    _write(data_dir, "auto_translate.json", {"111": {"enabled": False, "channels": ["1"]}})
    assert AutoTranslateStore().guilds == {111: {"enabled": False, "channels": {}, "excluded": set()}}


def test_a_bad_mute_drops_only_that_user(data_dir):
    _write(data_dir, "translate_mute.json", {"111": {"1": None, "2": "soon", "x": 5.0, "3": 9.5}})
    assert MuteStore().mutes == {111: {1: None, 3: 9.5}}


def test_a_bad_glossary_term_drops_only_that_term(data_dir):
    _write(data_dir, "glossary.json", {"111": ["a", 5, "b"], "222": "not a list"})
    assert GlossaryStore().guilds == {111: ["a", "b"]}


@pytest.mark.parametrize("bad", ["x", 1.9, True, None, "-5", "1 2"])
def test_an_id_is_an_int_or_a_string_of_digits(data_dir, bad):
    _write(data_dir, "authorized_servers.json", {"authorized_guild_ids": [111, bad, "222"]})
    assert GuildAuthStore().guild_ids == {111, 222}


def test_a_bad_counter_drops_only_that_counter(data_dir):
    _write(data_dir, "stats.json", {"111": {"total": "1", "by_language": {"ja": 2, "fr": "x"}, "since": 5, "api_calls": 4},
                                    "x": {}, "222": []})
    store = StatsStore()
    assert store.guilds == {111: {"by_language": {"ja": 2}, "api_calls": 4}}
    assert store.get(111)["total"] == 0


@pytest.mark.parametrize("field, bad, default", [
    ("access_enabled", "false", False), ("access_enabled", 1, False), ("system_prompt", 5, ""),
    ("usage_day", None, ""), ("usage_counts", [], {}), ("daily_limits", "x", {}),
    ("total_counts", [], {}), ("total_since", 5, ""),
    ("allowed_user_ids", 7, set()), ("system_user_ids", {"1": 1}, set()), ("user_system_prompts", [], {}),
])
def test_a_bad_ask_field_falls_back_to_its_default_and_keeps_the_rest(data_dir, field, bad, default):
    good = {"system_prompt": "p", "allowed_user_ids": [201], "access_enabled": True, "usage_day": "2026-12-01",
            "usage_counts": {"100": 3}, "total_counts": {"100": 9}, "total_since": "2026-11-02",
            "daily_limits": {"201": 5}, "user_system_prompts": {"201": "mine"},
            "system_user_ids": [201]}
    _write(data_dir, "ask_config.json", {**good, field: bad})
    expected = {**good, field: sorted(default) if isinstance(default, set) else default}
    assert AskConfigStore().dump() == expected


def test_a_bad_ask_id_or_prompt_drops_only_that_one(data_dir):
    _write(data_dir, "ask_config.json", {"allowed_user_ids": [201, 2.5, "202"],
                                         "user_system_prompts": {"201": "mine", "x": "bad", "202": 7, "203": ""}})
    store = AskConfigStore()
    assert (store.allowed_user_ids, store.user_system_prompts) == ({201, 202}, {201: "mine"})
