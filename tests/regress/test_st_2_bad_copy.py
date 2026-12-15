"""BH-ST-2 (decision W2): a file load() could not take whole is copied to <file>.<UTC YYYYmmdd-HHMMSS>.bad first,
once per distinct content, and no save replaces the file before that copy exists."""
import builtins
import json
import re
import stat

from translatebot.stores import base
from translatebot.stores.guild import GlossaryStore, GuildAuthStore


def _bad_copies(data_dir, filename):
    return [p for p in data_dir.iterdir() if re.fullmatch(re.escape(filename) + r"\.\d{8}-\d{6}\.bad", p.name)]


def test_an_unreadable_file_is_copied_byte_for_byte_and_owner_only(data_dir):
    path = data_dir / "authorized_servers.json"
    path.write_bytes(b'{"authorized_guild_ids": [111,')
    GuildAuthStore()
    [copy] = _bad_copies(data_dir, "authorized_servers.json")
    assert copy.read_bytes() == b'{"authorized_guild_ids": [111,'
    assert stat.S_IMODE(copy.stat().st_mode) == 0o600


def test_a_file_with_one_skipped_entry_is_copied_too(data_dir):
    (data_dir / "glossary.json").write_text(json.dumps({"111": ["a"], "abc": ["b"]}), encoding="utf-8")
    assert GlossaryStore().guilds == {111: ["a"]}
    assert len(_bad_copies(data_dir, "glossary.json")) == 1


def test_a_good_file_leaves_no_copy(data_dir):
    GuildAuthStore()
    GlossaryStore()
    assert not list(data_dir.glob("*.bad"))


def test_restarts_keep_one_copy_per_distinct_content(data_dir):
    path = data_dir / "glossary.json"
    path.write_text(json.dumps({"111": ["a"], "abc": ["b"]}), encoding="utf-8")
    (data_dir / "glossary.json.20000101-000000.bad").write_bytes(path.read_bytes())  # an earlier restart's copy
    GlossaryStore()
    GlossaryStore()
    assert len(_bad_copies(data_dir, "glossary.json")) == 1
    path.write_text(json.dumps({"111": ["a"], "abc": ["c"]}), encoding="utf-8")
    GlossaryStore()
    assert len(_bad_copies(data_dir, "glossary.json")) == 2


def _refuse_bad_copies(monkeypatch):
    real_open = builtins.open

    def failing_open(file, *args, **kwargs):
        if str(file).endswith(".bad"):
            raise OSError("disk full")
        return real_open(file, *args, **kwargs)
    monkeypatch.setattr(base, "open", failing_open, raising=False)


def test_no_save_replaces_the_file_until_its_copy_exists(data_dir, monkeypatch, caplog):
    path = data_dir / "glossary.json"
    original = json.dumps({"111": ["a"], "abc": ["b"]})
    path.write_text(original, encoding="utf-8")
    with monkeypatch.context() as patch:
        _refuse_bad_copies(patch)
        caplog.clear()
        store = GlossaryStore()
        assert store.add(111, "c") is True and store.save() is False
        assert store.unsaved is True
        assert path.read_text(encoding="utf-8") == original
        refusals = [r for r in caplog.records if r.getMessage().startswith("Failed to keep a copy of glossary.json")]
        assert len(refusals) == 1  # logged once per store, not on every save
    assert store.save() is True and store.unsaved is False  # the copy can be made now: it is, then the save goes ahead
    assert [p.read_text(encoding="utf-8") for p in _bad_copies(data_dir, "glossary.json")] == [original]
    assert json.loads(path.read_text(encoding="utf-8")) == {"111": ["a", "c"]}
