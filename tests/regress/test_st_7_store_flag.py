"""BH-ST-7, store half (INDEX 1B): `unsaved` follows the last save(), and authorize/revoke log only what was saved."""
import os

from translatebot.stores.guild import GuildAuthStore


def _fail_replace(monkeypatch):
    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", broken)


def test_unsaved_is_cleared_by_the_next_good_save(data_dir, monkeypatch):
    store = GuildAuthStore()
    with monkeypatch.context() as patch:
        _fail_replace(patch)
        assert store.save() is False and store.unsaved is True
    assert store.save() is True and store.unsaved is False


def test_authorize_and_revoke_do_not_log_success_when_the_save_failed(data_dir, monkeypatch, caplog):
    store = GuildAuthStore()
    _fail_replace(monkeypatch)
    caplog.clear()
    with caplog.at_level("INFO", logger="translate_bot"):
        store.authorize(5)
        store.revoke(111)
    assert [r.getMessage().split(":")[0] for r in caplog.records] == ["Failed to save authorized_servers.json"] * 2
