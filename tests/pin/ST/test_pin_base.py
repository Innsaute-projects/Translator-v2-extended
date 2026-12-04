"""Characterization of stores/base.py:JsonStore (task 7). Describes current behaviour, odd results included."""
import json

import pytest

from translatebot.stores.base import JsonStore
from translatebot.stores.guild import GlossaryStore


class _Plain(JsonStore):
    filename = "plain.json"

    def load(self, raw):
        self.raw = raw

    def dump(self):
        return {"raw": self.raw}


def test_missing_file_loads_empty(data_dir):
    store = _Plain()
    assert store.raw == {}
    assert store.path == data_dir / "plain.json"


def test_existing_file_is_loaded(data_dir):
    (data_dir / "plain.json").write_text('{"a": 1}', encoding="utf-8")
    assert _Plain().raw == {"a": 1}


def test_corrupt_file_logs_and_loads_empty(data_dir, caplog):
    (data_dir / "plain.json").write_text("{not json", encoding="utf-8")
    with caplog.at_level("ERROR", logger="translate_bot"):
        store = _Plain()
    assert store.raw == {}
    assert [r.getMessage().split(":")[0] for r in caplog.records] == ["Failed to load plain.json"]


def test_load_error_in_subclass_falls_back_to_empty(data_dir):
    # A file that parses but does not fit the store's shape is treated like a corrupt one.
    (data_dir / "glossary.json").write_text('["not", "a", "dict"]', encoding="utf-8")
    assert GlossaryStore().guilds == {}


def test_base_load_and_dump_are_abstract(data_dir):
    with pytest.raises(NotImplementedError):
        JsonStore.load(object(), {})
    with pytest.raises(NotImplementedError):
        JsonStore.dump(object())


def test_save_writes_indented_json_and_removes_tmp(data_dir):
    store = _Plain()
    store.raw = {"b": [1, 2]}
    assert store.save() is True
    text = (data_dir / "plain.json").read_text(encoding="utf-8")
    assert text == json.dumps({"raw": {"b": [1, 2]}}, indent=2)
    assert not (data_dir / "plain.json.tmp").exists()


def test_save_failure_returns_false_and_logs(data_dir, caplog):
    store = _Plain()
    store.raw = object()  # not JSON-serialisable
    with caplog.at_level("ERROR", logger="translate_bot"):
        assert store.save() is False
    assert caplog.records[-1].getMessage().startswith("Failed to save plain.json: ")
    assert not (data_dir / "plain.json").exists()
