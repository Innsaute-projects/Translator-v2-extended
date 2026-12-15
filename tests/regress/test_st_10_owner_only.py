"""BH-ST-10 (decision W8): every data file is owner-only (0600): written so, and made so when it is loaded."""
import os
import stat

import pytest

from translatebot.api.keys import ApiKeyStore
from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore
from translatebot.stores.usage import AskConfigStore, CommandSyncStore, StatsStore

STORES = [ApiKeyStore, AskConfigStore, AutoTranslateStore, CommandSyncStore, GlossaryStore, GuildAuthStore, MuteStore,
          StatsStore]


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.parametrize("store_class", STORES, ids=lambda cls: cls.filename)
def test_a_save_leaves_the_file_owner_only(data_dir, store_class):
    path = data_dir / store_class.filename
    store = store_class()
    if path.exists():
        path.chmod(0o644)  # e.g. replaced by hand after the load
    old = os.umask(0o022)
    try:
        assert store.save() is True
    finally:
        os.umask(old)
    assert _mode(path) == 0o600


@pytest.mark.skipif(os.name != "posix", reason="mode bits only mean this on POSIX")
def test_loading_a_world_readable_file_makes_it_owner_only_and_logs_once(data_dir, caplog):
    path = data_dir / "api_keys.json"
    path.chmod(0o644)
    caplog.clear()
    ApiKeyStore()
    ApiKeyStore()
    assert _mode(path) == 0o600
    assert [r.getMessage() for r in caplog.records] == ["Made api_keys.json readable by its owner only."]
