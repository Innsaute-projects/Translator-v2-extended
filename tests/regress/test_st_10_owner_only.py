"""BH-ST-10 (decision W8): every data file is written owner-only (0600), also over a file that was world-readable."""
import os
import stat

import pytest

from translatebot.api.keys import ApiKeyStore
from translatebot.stores.guild import AutoTranslateStore, GlossaryStore, GuildAuthStore, MuteStore
from translatebot.stores.usage import AskConfigStore, CommandSyncStore, StatsStore

STORES = [ApiKeyStore, AskConfigStore, AutoTranslateStore, CommandSyncStore, GlossaryStore, GuildAuthStore, MuteStore,
          StatsStore]


@pytest.mark.parametrize("store_class", STORES, ids=lambda cls: cls.filename)
def test_a_save_leaves_the_file_owner_only(data_dir, store_class):
    path = data_dir / store_class.filename
    if path.exists():
        path.chmod(0o644)
    old = os.umask(0o022)
    try:
        assert store_class().save() is True
    finally:
        os.umask(old)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
