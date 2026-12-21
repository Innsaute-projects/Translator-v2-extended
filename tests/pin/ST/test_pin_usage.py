"""Characterization of stores/usage.py (task 7). Describes current behaviour, odd results included."""
import datetime
import json

import discord
import pytest

from translatebot.stores.usage import AskConfigStore, CommandSyncStore, StatsStore, _empty_stats


NEW_AT_ZERO = {"api_calls_day": "", "api_calls_today": 0, "not_needed": 0}  # counters added by task 46


def saved(data_dir, name):
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


@pytest.fixture
def utc_now(monkeypatch):
    holder = {"now": datetime.datetime(2026, 12, 5, 10, 0, tzinfo=datetime.timezone.utc)}
    monkeypatch.setattr(discord.utils, "utcnow", lambda: holder["now"])
    return holder


def test_empty_stats_shape_is_fresh_each_time():
    assert _empty_stats() == {"total": 0, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 0, **NEW_AT_ZERO}
    assert _empty_stats()["by_language"] is not _empty_stats()["by_language"]


# -- StatsStore ------------------------------------------------------------------------------

def test_stats_load_dump(data_dir):
    store = StatsStore()
    assert store.dirty is False
    assert store.dump() == {"111": {"total": 12, "by_language": {"ja": 7, "fr": 5}, "since": "2026-11-01T00:00:00+00:00",
                                    "api_calls": 4, "cache_hits": 2}}


def test_stats_get_fills_missing_keys(data_dir):
    store = StatsStore()
    assert store.get(999) == _empty_stats()
    store.guilds[5] = {"total": 3}
    assert store.get(5) == {"total": 3, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 0, **NEW_AT_ZERO}
    assert store.guilds[5] == {"total": 3}  # get() never stores
    assert 999 not in store.guilds


def test_stats_get_returns_a_copy_of_by_language(data_dir):  # CL-ST-4 (decisions.md:20)
    store = StatsStore()
    got = store.get(111)
    assert got["by_language"] == {"ja": 7, "fr": 5} and got["by_language"] is not store.guilds[111]["by_language"]
    got["by_language"]["xx"] = 1
    assert store.guilds[111]["by_language"] == {"ja": 7, "fr": 5}
    assert store.get(999)["by_language"] is not store.get(999)["by_language"]
    assert store.dirty is False


def test_stats_record_translation(data_dir, utc_now):
    store = StatsStore()
    store.record_translation(111, "ja")
    store.record_translation(111, "de")
    assert store.guilds[111]["total"] == 14
    assert store.guilds[111]["by_language"] == {"ja": 8, "fr": 5, "de": 1}
    assert store.guilds[111]["since"] == "2026-11-01T00:00:00+00:00"  # existing value kept
    assert store.dirty is True


def test_stats_record_translation_new_guild_sets_since(data_dir, utc_now):
    store = StatsStore()
    store.record_translation(444, "unknown")
    assert store.guilds[444] == {"total": 1, "by_language": {"unknown": 1}, "since": "2026-12-05T10:00:00+00:00",
                                 "api_calls": 0, "cache_hits": 0, **NEW_AT_ZERO}


def test_stats_record_translation_tolerates_partial_entries(data_dir, utc_now):
    store = StatsStore()
    store.guilds[5] = {}
    store.record_translation(5, "fr")
    assert store.guilds[5] == {"total": 1, "by_language": {"fr": 1}, "since": "2026-12-05T10:00:00+00:00"}


def test_stats_label_is_stored_as_given(data_dir, utc_now):
    store = StatsStore()
    label = "English (heavily misspelled chat slang)"
    store.record_translation(111, label)
    assert store.guilds[111]["by_language"][label] == 1


def test_stats_record_api_call_and_cache_hit(data_dir):
    store = StatsStore()
    store.record_api_call(111)
    store.record_cache_hit(111)
    store.record_cache_hit(555)
    assert store.guilds[111]["api_calls"] == 5 and store.guilds[111]["cache_hits"] == 3
    assert store.guilds[555] == {"total": 0, "by_language": {}, "since": None, "api_calls": 0, "cache_hits": 1,
                                 **NEW_AT_ZERO}
    assert store.dirty is True


def test_stats_records_do_not_write_until_save_if_dirty(data_dir):
    store = StatsStore()
    path = data_dir / "stats.json"
    before = path.read_text(encoding="utf-8")
    store.record_api_call(111)
    assert path.read_text(encoding="utf-8") == before
    store.save_if_dirty()
    assert store.dirty is False
    assert saved(data_dir, "stats.json")["111"]["api_calls"] == 5


def test_stats_save_if_dirty_when_clean_does_not_write(data_dir):
    store = StatsStore()
    path = data_dir / "stats.json"
    path.unlink()
    store.save_if_dirty()
    assert not path.exists()


def test_stats_save_if_dirty_stays_dirty_when_save_fails(data_dir, monkeypatch):
    store = StatsStore()
    store.record_api_call(111)
    monkeypatch.setattr(store, "save", lambda: False)
    store.save_if_dirty()
    assert store.dirty is True


# -- CommandSyncStore ------------------------------------------------------------------------

def test_command_sync_load_dump(data_dir):
    store = CommandSyncStore()
    assert store.fingerprint == "" and store.dump() == {"fingerprint": ""}


def test_command_sync_coerces_and_saves(data_dir):
    (data_dir / "command_sync.json").write_text('{"fingerprint": null}', encoding="utf-8")
    assert CommandSyncStore().fingerprint == ""
    (data_dir / "command_sync.json").write_text('{"fingerprint": 123}', encoding="utf-8")
    store = CommandSyncStore()
    assert store.fingerprint == "123"
    store.fingerprint = "abc"
    assert store.save() is True and saved(data_dir, "command_sync.json") == {"fingerprint": "abc"}


# -- AskConfigStore --------------------------------------------------------------------------

def test_ask_load_dump(data_dir):
    store = AskConfigStore()
    assert (store.system_prompt, store.allowed_user_ids, store.access_enabled, store.usage_day, store.usage_counts) == (
        "", {201}, True, "2026-12-01", {100: 3})
    assert store.dump() == {"system_prompt": "", "allowed_user_ids": [201], "access_enabled": True,
                            "usage_day": "2026-12-01", "usage_counts": {"100": 3}, "daily_limits": {},
                            "total_counts": {"100": 3}, "total_since": "2026-12-01",
                            "user_system_prompts": {}, "system_user_ids": []}


def test_ask_load_defaults(data_dir):
    (data_dir / "ask_config.json").write_text("{}", encoding="utf-8")
    store = AskConfigStore()
    assert store.dump() == {"system_prompt": "", "allowed_user_ids": [], "access_enabled": False,
                            "usage_day": "", "usage_counts": {}, "daily_limits": {}, "total_counts": {}, "total_since": "",
                            "user_system_prompts": {}, "system_user_ids": []}


def test_ask_can_use(data_dir):
    store = AskConfigStore()
    assert store.can_use(100)                       # the owner always
    assert store.can_use(201)                       # allowed and access on
    assert not store.can_use(999)
    store.access_enabled = False
    assert not store.can_use(201) and store.can_use(100)


def test_ask_can_use_reads_the_owner_id_of_its_module(data_dir, set_constant):
    set_constant("OWNER_USER_ID", 555)
    store = AskConfigStore()
    assert store.can_use(555) and not store.can_use(100)


def test_ask_use_daily_quota_new_day_resets(data_dir, utc_now):
    store = AskConfigStore()
    assert store.use_daily_quota(100, 10) is True
    assert (store.usage_day, store.usage_counts) == ("2026-12-05", {100: 1})
    assert saved(data_dir, "ask_config.json")["usage_counts"] == {"100": 1}


def test_ask_use_daily_quota_limit(data_dir, utc_now):
    store = AskConfigStore()
    store.usage_day, store.usage_counts = "2026-12-05", {100: 2}
    assert store.use_daily_quota(100, 3) is True
    assert store.use_daily_quota(100, 3) is False
    assert store.usage_counts == {100: 3}


def test_ask_use_daily_quota_unlimited_and_rejected_does_not_save(data_dir, utc_now):
    store = AskConfigStore()
    store.usage_day, store.usage_counts = "2026-12-05", {100: 50}
    assert store.use_daily_quota(100, 0) is True and store.usage_counts == {100: 51}
    path = data_dir / "ask_config.json"
    path.unlink()
    assert store.use_daily_quota(100, 1) is False  # 51 used
    assert not path.exists()


def test_ask_use_daily_quota_rejected_on_a_new_day_does_not_save_the_reset(data_dir, utc_now):
    # A negative limit is truthy and 0 >= -1, so the call is rejected after the in-memory day reset.
    store = AskConfigStore()
    assert store.use_daily_quota(100, -1) is False
    assert (store.usage_day, store.usage_counts) == ("2026-12-05", {})
    assert saved(data_dir, "ask_config.json")["usage_day"] == "2026-12-01"


def test_ask_setters(data_dir):
    store = AskConfigStore()
    store.set_system_prompt("  be brief \n")
    store.set_access_enabled(False)
    data = saved(data_dir, "ask_config.json")
    assert data["system_prompt"] == "be brief" and data["access_enabled"] is False


def test_ask_allow_disallow(data_dir):
    store = AskConfigStore()
    assert store.allow(201) is False
    assert store.allow(202) is True
    assert saved(data_dir, "ask_config.json")["allowed_user_ids"] == [201, 202]
    assert store.disallow(999) is False
    assert store.disallow(201) is True
    assert saved(data_dir, "ask_config.json")["allowed_user_ids"] == [202]
