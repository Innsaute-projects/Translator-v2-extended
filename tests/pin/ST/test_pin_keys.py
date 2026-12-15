"""Characterization of api/keys.py (task 7). Describes current behaviour, odd results included."""
import json
import time

import pytest

from translatebot.api.keys import ApiKey, ApiKeyStore, normalize_endpoint


@pytest.mark.parametrize("url, expected", [
    ("https://x.ai/v1", "https://x.ai/v1/chat/completions"),
    ("https://x.ai/v1/", "https://x.ai/v1/chat/completions"),
    ("  https://x.ai/v1  ", "https://x.ai/v1/chat/completions"),
    ("https://x.ai/v1/chat/completions", "https://x.ai/v1/chat/completions"),
    ("https://x.ai/v1/chat/completions/", "https://x.ai/v1/chat/completions"),
    ("https://x.ai/v1///", "https://x.ai/v1/chat/completions"),
    ("", "/chat/completions"),
])
def test_normalize_endpoint(url, expected):
    assert normalize_endpoint(url) == expected


def test_api_key_defaults():
    key = ApiKey("k", "u", "secret", "m")
    assert key.interval == 5.0 and key.busy is False and key.finished_at == float("-inf")
    assert (key.cooldown_until, key.strikes, key.disabled_reason, key.alerted, key.calls, key.failures,
            key.last_error) == (0.0, 0, "", False, 0, 0, "")


def test_ready_at_is_the_later_of_interval_and_cooldown():
    key = ApiKey("k", "u", "s", "m", interval=5.0)
    assert key.ready_at() == 0.0  # never used: the 0.0 cooldown beats -inf + interval
    key.finished_at = 100.0
    assert key.ready_at() == 105.0
    key.cooldown_until = 200.0
    assert key.ready_at() == 200.0


def test_status_order_disabled_busy_cooling_ready():
    key = ApiKey("k", "u", "s", "m")
    assert key.status() == "ready"
    key.cooldown_until = time.monotonic() + 30
    assert key.status() in ("cooling down (30s)", "cooling down (29s)")
    key.busy = True
    assert key.status() == "busy"
    key.disabled_reason = "invalid key"
    assert key.status() == "disabled (invalid key)"
    key.disabled_reason, key.busy, key.cooldown_until = "", False, time.monotonic() - 1
    assert key.status() == "ready"


def test_store_load_dump(data_dir):
    store = ApiKeyStore()
    assert [(k.name, k.api_key, k.interval) for k in store.keys] == [("key1", "test-key-1", 5.0), ("key2", "test-key-2", 0.0)]
    assert store.dump() == json.loads((data_dir / "api_keys.json").read_text(encoding="utf-8"))


def test_store_load_defaults_interval_and_ignores_extra_fields(data_dir):
    (data_dir / "api_keys.json").write_text(json.dumps({"keys": [
        {"name": "a", "url": "u", "api_key": "s", "model": "m", "busy": True, "extra": 1}]}), encoding="utf-8")
    [key] = ApiKeyStore().keys
    assert key.interval == 5.0 and key.busy is False
    assert ApiKeyStore().dump() == {"keys": [{"name": "a", "url": "u", "api_key": "s", "model": "m", "interval": 5.0}]}


def test_store_load_with_a_missing_required_field_skips_only_that_key(data_dir, caplog):  # BH-ST-4 (W2)
    (data_dir / "api_keys.json").write_text(json.dumps({"keys": [
        {"name": "a", "url": "u", "api_key": "s", "model": "m"}, {"name": "b"}]}), encoding="utf-8")
    with caplog.at_level("ERROR", logger="translate_bot"):
        store = ApiKeyStore()
    assert [key.name for key in store.keys] == ["a"]
    assert caplog.records[-1].getMessage() == "Skipped a bad entry in api_keys.json (key #2): no url"


def test_get_and_next_name(data_dir):
    store = ApiKeyStore()
    assert store.get("key2").api_key == "test-key-2" and store.get("nope") is None
    assert store.next_name() == "key3"
    store.keys[0].name = "renamed"
    assert store.next_name() == "key1"


def test_add_and_remove_save(data_dir):
    store = ApiKeyStore()
    store.add(ApiKey("key3", "u", "s", "m", interval=1.5))
    assert [k["name"] for k in json.loads((data_dir / "api_keys.json").read_text())["keys"]] == ["key1", "key2", "key3"]
    assert store.remove("key1") is True
    assert store.remove("key1") is False
    assert [k["name"] for k in json.loads((data_dir / "api_keys.json").read_text())["keys"]] == ["key2", "key3"]


def test_remove_unknown_does_not_save(data_dir):
    store = ApiKeyStore()
    path = data_dir / "api_keys.json"
    path.unlink()
    assert store.remove("nope") is False
    assert not path.exists()
