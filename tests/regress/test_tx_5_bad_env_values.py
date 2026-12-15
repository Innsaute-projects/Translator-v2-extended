"""BH-TX-5: a malformed number or ID list in the environment keeps a usable default and load_config() names it."""
from translatebot import config


def test_bad_number_keeps_the_default_and_is_listed_by_load_config(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("RANGE_QUEUE_MAX", "abc")
    assert config._env_number("RANGE_QUEUE_MAX", int, 3) == 3
    assert config.load_config() == ["RANGE_QUEUE_MAX must be a whole number, got 'abc'"]


def test_bad_id_list_entry_is_named_and_the_rest_is_kept(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("WATCHED_CHANNEL_IDS", "1, abc,3")
    assert config._id_set("WATCHED_CHANNEL_IDS") == {1, 3}
    assert config.load_config() == ["WATCHED_CHANNEL_IDS has entries that are not whole numbers: 'abc'"]


def test_bad_owner_id_is_reported_once_not_also_as_missing(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("OWNER_USER_ID", "12 34")
    monkeypatch.setattr(config, "OWNER_USER_ID", config._env_number("OWNER_USER_ID", int, 0))
    assert config.load_config() == ["OWNER_USER_ID must be a whole number, got '12 34'"]


def test_non_finite_and_huge_numbers_use_the_default(monkeypatch):
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("RANGE_TRANSLATE_COOLDOWN_SECONDS", "inf")
    monkeypatch.setenv("CACHE_MAX_CHARS", "9" * 5000)  # more digits than int() will parse
    assert config._env_number("RANGE_TRANSLATE_COOLDOWN_SECONDS", float, 60.0) == 60.0
    assert config._env_number("CACHE_MAX_CHARS", int, 20000000) == 20000000
    assert len(config.load_config()) == 2
