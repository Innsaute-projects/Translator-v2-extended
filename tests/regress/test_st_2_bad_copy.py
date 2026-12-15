"""BH-ST-2 (decision W2): a file load() could not take whole is copied to <file>.<UTC YYYYmmdd-HHMMSS>.bad first."""
import json
import re
import stat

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
