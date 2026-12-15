"""BH-ST-5: a saved key whose fields have the wrong type is skipped at load, so it can never reach the dispatcher."""
import json

import pytest

from translatebot.api.keys import ApiKeyStore

GOOD = {"name": "key1", "url": "http://x", "api_key": "s", "model": "m", "interval": 2}


@pytest.mark.parametrize("field, value", [
    ("interval", "2"), ("interval", True), ("interval", -1), ("interval", float("nan")), ("interval", float("inf")),
    ("api_key", 123), ("name", None), ("model", ["m"]),
])
def test_a_key_with_a_wrongly_typed_field_is_skipped_and_the_others_load(data_dir, field, value):
    bad = {**GOOD, "name": "key2", field: value}
    (data_dir / "api_keys.json").write_text(json.dumps({"keys": [GOOD, bad]}), encoding="utf-8")
    assert [(key.name, key.interval) for key in ApiKeyStore().keys] == [("key1", 2)]
