"""Characterization of stores/guild.py (task 7). Describes current behaviour, odd results included."""
import json
import types

import pytest

from translatebot.stores import guild as guild_module
from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore, NotMeStore


def saved(data_dir, name):
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


# -- GuildAuthStore --------------------------------------------------------------------------

def test_auth_load_dump_roundtrip(data_dir):
    store = GuildAuthStore()
    assert store.guild_ids == {111, 222}
    assert store.dump() == {"authorized_guild_ids": [111, 222]}


def test_auth_is_authorized(data_dir):
    store = GuildAuthStore()
    assert store.is_authorized(111) and not store.is_authorized(333) and not store.is_authorized(None)


def test_auth_authorize_saves_and_logs(data_dir, caplog):
    store = GuildAuthStore()
    with caplog.at_level("INFO", logger="translate_bot"):
        store.authorize(333)
        store.authorize(333)  # repeating it saves and logs again
    assert saved(data_dir, "authorized_servers.json") == {"authorized_guild_ids": [111, 222, 333]}
    assert [r.getMessage() for r in caplog.records] == ["Guild 333 has been authorized."] * 2


def test_auth_revoke_known_saves_and_logs_unknown_does_nothing(data_dir, caplog):
    store = GuildAuthStore()
    path = data_dir / "authorized_servers.json"
    with caplog.at_level("INFO", logger="translate_bot"):
        path.unlink()
        store.revoke(999)
        assert not path.exists() and caplog.records == []  # unknown guild: no save, no log
        store.revoke(111)
    assert saved(data_dir, "authorized_servers.json") == {"authorized_guild_ids": [222]}
    assert [r.getMessage() for r in caplog.records] == ["Guild 111 authorization has been revoked."]


# -- AutoTranslateStore ----------------------------------------------------------------------

def test_auto_load_dump(data_dir):
    store = AutoTranslateStore()
    assert store.guilds == {111: {"enabled": True, "channels": {3001: True, 3002: False}},
                            222: {"enabled": False, "channels": {4001: True}}}
    assert store.dump() == {"111": {"enabled": True, "channels": {"3001": True, "3002": False}},
                            "222": {"enabled": False, "channels": {"4001": True}}}


def test_auto_load_defaults_for_missing_keys(data_dir):
    (data_dir / "auto_translate.json").write_text('{"5": {}}', encoding="utf-8")
    assert AutoTranslateStore().guilds == {5: {"enabled": True, "channels": {}}}


@pytest.mark.parametrize("guild, channel, parent, expected", [
    (111, 3001, None, True),    # channel override on
    (111, 3002, None, False),   # channel override off
    (111, 9, 3002, False),      # thread: parent's override
    (111, 3002, 3001, False),   # own override beats the parent's
    (111, 9, None, True),       # server setting
    (222, 9, None, False),      # server setting off
    (222, 4001, None, True),    # override on in a disabled server
    (333, 1, None, True),       # unknown guild: on
    (111, 9, 8, True),          # parent without override: server setting
])
def test_auto_is_enabled(data_dir, guild, channel, parent, expected):
    assert AutoTranslateStore().is_enabled(guild, channel, parent) is expected


def test_auto_set_guild_creates_entry_and_saves(data_dir):
    store = AutoTranslateStore()
    store.set_guild(333, False)
    assert store.guilds[333] == {"enabled": False, "channels": {}}
    assert saved(data_dir, "auto_translate.json")["333"] == {"enabled": False, "channels": {}}
    store.set_guild(111, False)
    assert store.guilds[111]["enabled"] is False and store.guilds[111]["channels"] == {3001: True, 3002: False}


def test_auto_set_channel_saves(data_dir):
    store = AutoTranslateStore()
    store.set_channel(333, 5000, True)
    store.set_channel(111, 3001, False)
    assert store.guilds[333] == {"enabled": True, "channels": {5000: True}}
    assert saved(data_dir, "auto_translate.json")["111"]["channels"] == {"3001": False, "3002": False}


def test_auto_is_enabled_does_not_create_entries(data_dir):
    store = AutoTranslateStore()
    store.is_enabled(333, 1)
    assert 333 not in store.guilds


# -- MuteStore -------------------------------------------------------------------------------

@pytest.fixture
def clock(monkeypatch):
    now = types.SimpleNamespace(value=1000.0)
    monkeypatch.setattr(guild_module, "time", types.SimpleNamespace(time=lambda: now.value))
    return now


def test_mute_load_dump(data_dir):
    store = MuteStore()
    assert store.mutes == {111: {203: None, 204: 4102444800.0}, 222: {}}
    assert store.dump() == {"111": {"203": None, "204": 4102444800.0}, "222": {}}


def test_mute_is_muted_cases(data_dir, clock):
    store = MuteStore()
    assert store.is_muted(111, 203) and store.is_muted(111, 204)
    assert not store.is_muted(111, 999) and not store.is_muted(999, 203)
    store.mutes[111][300] = 999.0   # already expired
    store.mutes[111][301] = 1000.0  # expires exactly now: expired (expiry > now is required)
    store.mutes[111][302] = 1000.5
    assert not store.is_muted(111, 300) and not store.is_muted(111, 301) and store.is_muted(111, 302)
    assert 300 not in store.mutes[111] and 301 not in store.mutes[111]


def test_mute_expired_is_dropped_and_saved(data_dir, clock):
    store = MuteStore()
    store.mutes[111][300] = 1.0
    store.is_muted(111, 300)
    assert saved(data_dir, "translate_mute.json") == {"111": {"203": None, "204": 4102444800.0}, "222": {}}


def test_mute_unexpired_check_does_not_save(data_dir, clock):
    store = MuteStore()
    path = data_dir / "translate_mute.json"
    path.unlink()
    store.is_muted(111, 203)
    store.is_muted(111, 999)
    assert not path.exists()


def test_mute_mute_sets_expiry_and_saves(data_dir, clock):
    store = MuteStore()
    store.mute(333, 7, 60)
    store.mute(333, 8, None)
    store.mute(333, 9, 0)
    assert store.mutes[333] == {7: 1060.0, 8: None, 9: 1000.0}
    assert saved(data_dir, "translate_mute.json")["333"] == {"7": 1060.0, "8": None, "9": 1000.0}


def test_mute_unmute(data_dir):
    store = MuteStore()
    assert store.unmute(111, 203) is True
    assert store.unmute(111, 203) is False
    assert store.unmute(999, 1) is False
    assert saved(data_dir, "translate_mute.json")["111"] == {"204": 4102444800.0}


def test_mute_active_sorted_and_prunes_expired(data_dir, clock):
    store = MuteStore()
    store.mutes[111].update({10: 5.0, 2: 2000.0})
    assert store.active(111) == [(2, 2000.0), (203, None), (204, 4102444800.0)]
    assert 10 not in store.mutes[111]
    assert store.active(999) == []


# -- GlossaryStore ---------------------------------------------------------------------------

def test_glossary_load_dump_terms(data_dir):
    store = GlossaryStore()
    assert store.guilds == {111: ["Kirito", "GG"], 222: ["Nakama"]}
    assert store.dump() == {"111": ["Kirito", "GG"], "222": ["Nakama"]}
    assert store.terms(111) == ["Kirito", "GG"] and store.terms(999) == []


def test_glossary_terms_returns_a_copy(data_dir):
    store = GlossaryStore()
    store.terms(111).append("x")
    assert store.guilds[111] == ["Kirito", "GG"]


def test_glossary_add(data_dir):
    store = GlossaryStore()
    assert store.add(111, "gg") is False       # case-insensitive duplicate
    assert store.add(111, "Nami") is True
    assert store.add(333, "New") is True
    assert store.guilds[111] == ["Kirito", "GG", "Nami"]
    assert saved(data_dir, "glossary.json")["333"] == ["New"]


def test_glossary_add_duplicate_does_not_save(data_dir):
    store = GlossaryStore()
    (data_dir / "glossary.json").unlink()
    assert store.add(111, "KIRITO") is False
    assert not (data_dir / "glossary.json").exists()


def test_glossary_remove(data_dir):
    store = GlossaryStore()
    assert store.remove(111, "kirito") is True
    assert store.remove(111, "kirito") is False
    assert store.remove(999, "x") is False
    assert saved(data_dir, "glossary.json")["111"] == ["GG"]


def test_glossary_find_uses_lower_not_casefold(data_dir):
    store = GlossaryStore()
    store.guilds[111].append("Straße")
    assert store.add(111, "STRASSE") is True  # lower() keeps the sharp s distinct from ss


# -- NotMeStore ------------------------------------------------------------------------------

def test_notme_load_dump(data_dir):
    store = NotMeStore()
    assert store.opted_out == {111: {201}, 222: set()}
    assert store.locked == {111: {202}}
    assert store.dump() == {"opted_out": {"111": [201], "222": []}, "locked_users": {"111": [202]}}


def test_notme_queries(data_dir):
    store = NotMeStore()
    assert store.is_opted_out(111, 201) and not store.is_opted_out(111, 202) and not store.is_opted_out(9, 201)
    assert store.is_locked(111, 202) and not store.is_locked(111, 201) and not store.is_locked(9, 202)
    assert store.user_ids(111) == [201] and store.user_ids(9) == []
    assert store.locked_user_ids(111) == [202] and store.locked_user_ids(9) == []


def test_notme_toggle(data_dir):
    store = NotMeStore()
    assert store.toggle(111, 205) is True
    assert store.toggle(111, 205) is False
    assert store.toggle(111, 201) is False       # was opted out, now back in
    assert store.toggle(333, 1) is True
    assert saved(data_dir, "notme.json")["opted_out"] == {"111": [], "222": [], "333": [1]}


def test_notme_toggle_ignores_lock(data_dir):
    store = NotMeStore()
    assert store.toggle(111, 202) is True  # a locked user can still be toggled here; the caller checks the lock
    assert store.is_locked(111, 202)


def test_notme_set_locked(data_dir):
    store = NotMeStore()
    assert store.set_locked(111, 202, True) is False      # already locked
    assert store.set_locked(111, 201, True) is True       # locking clears the opt-out
    assert store.opted_out[111] == set() and store.locked[111] == {201, 202}
    assert store.set_locked(111, 201, False) is True
    assert store.set_locked(111, 201, False) is False
    assert store.set_locked(999, 5, False) is False
    assert 999 not in store.locked  # CL-ST-5 (decisions.md:20): a no-op unlock creates no entry
    assert saved(data_dir, "notme.json")["locked_users"]["111"] == [202]


def test_notme_noop_unlock_leaves_no_empty_entry_in_the_file(data_dir):  # CL-ST-5 (decisions.md:20)
    store = NotMeStore()
    assert store.set_locked(999, 5, False) is False
    store.toggle(111, 205)  # any save writes the whole file
    assert saved(data_dir, "notme.json")["locked_users"] == {"111": [202]}
    store.set_locked(111, 202, False)  # a real unlock keeps its (now empty) entry
    assert saved(data_dir, "notme.json")["locked_users"] == {"111": []}


def test_notme_set_locked_unknown_guild_does_not_create_opt_out_entry(data_dir):
    store = NotMeStore()
    store.set_locked(777, 5, True)
    assert 777 not in store.opted_out
    assert store.locked[777] == {5}
