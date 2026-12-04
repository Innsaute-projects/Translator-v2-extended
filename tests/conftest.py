"""Shared test setup (kickoff scaffold; orchestrator-owned).

Runs before any translatebot import, so the bot never sees the developer's real .env or data/:
- every config environment variable is removed from os.environ;
- TRANSLATOR_ENV_FILE points at a temp copy of fixtures/env.test (the /config command writes to it);
- TRANSLATOR_DATA_DIR points at a session temp copy of fixtures/data.
Per-test isolation: use the `data_dir` fixture, which copies fixtures/data to tmp_path and points
translatebot.config.DATA_DIR at it (stores read config.DATA_DIR when they are constructed).
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"
GOLDEN = FIXTURES / "golden"

# Every environment variable the bot reads (original .env keys, SETTINGS keys, module constants).
CONFIG_ENV_KEYS = {
    "DISCORD_BOT_TOKEN", "MASTER_PASSWORD", "OWNER_USER_ID", "WATCHED_CHANNEL_IDS", "IGNORED_USER_IDS",
    "CACHE_MAX_ENTRIES", "CACHE_MAX_CHARS", "RANGE_TRANSLATE_COOLDOWN_SECONDS",
    "PASSWORD_ATTEMPT_COOLDOWN_SECONDS", "RANGE_QUEUE_MAX", "TRANSLATION_API_URL", "TRANSLATION_API_KEY",
    "TRANSLATION_MODEL", "TARGET_LANGUAGE", "BATCH_WINDOW_SECONDS", "MAX_BATCH_AGE_SECONDS",
    "API_CALL_INTERVAL_SECONDS", "ASK_DAILY_LIMIT", "OUTPUT_MODE", "TRANSLATIONS_CHANNEL_ID",
    "MAX_CONTEXT_TOKENS", "LANGDETECT_CONFIDENCE_THRESHOLD", "MIN_TEXT_LENGTH", "MAX_CONTEXT_MESSAGES",
    "TRANSLATION_NOTE_PERSONALITY", "ENABLE_REASONING", "REASONING_EFFORT", "LOG_CHANNEL_ID",
    "FORCE_TRANSLATE_EMOJI", "TRANSLATOR_ENV_FILE", "TRANSLATOR_DATA_DIR",
}
for _key in CONFIG_ENV_KEYS:
    os.environ.pop(_key, None)

_SESSION_TMP = Path(tempfile.mkdtemp(prefix="translatebot-tests-"))
shutil.copy(FIXTURES / "env.test", _SESSION_TMP / "env.test")
shutil.copytree(FIXTURES / "data", _SESSION_TMP / "data")
os.environ["TRANSLATOR_ENV_FILE"] = str(_SESSION_TMP / "env.test")
os.environ["TRANSLATOR_DATA_DIR"] = str(_SESSION_TMP / "data")

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))  # so tests can `import fakes`, `import helpers`

from translatebot import config  # noqa: E402

_errors = config.load_config()
assert not _errors, f"fixture config does not load: {_errors}"


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _fresh_cfg():
    """Every test starts from the fixture configuration, whatever an earlier test changed."""
    saved = dict(vars(config.cfg))
    yield
    vars(config.cfg).clear()
    vars(config.cfg).update(saved)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """A private copy of fixtures/data; stores constructed during the test read and write it."""
    target = tmp_path / "data"
    shutil.copytree(FIXTURES / "data", target)
    monkeypatch.setattr(config, "DATA_DIR", target)
    return target


@pytest.fixture
def make_bot(data_dir):
    """Factory: a TranslateBot built offline on the test's data_dir, with every command registered."""
    def build():
        from translatebot.bot.core import TranslateBot
        from translatebot.commands import register_commands
        bot = TranslateBot()
        register_commands(bot)
        return bot
    return build
