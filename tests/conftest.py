"""Shared test setup (kickoff scaffold; orchestrator-owned).

Runs before any translatebot import, so the bot never sees the developer's real .env or data/:
- every config environment variable is removed from os.environ;
- TRANSLATOR_ENV_FILE points at a temp copy of fixtures/env.test (the /config command writes to it);
- TRANSLATOR_DATA_DIR points at a session temp copy of fixtures/data.
Per-test isolation:
- every test gets its own copy of fixtures/env.test as ENV_FILE (autouse), so /config writes never leak;
- `data_dir` copies fixtures/data to tmp_path and points translatebot.config.DATA_DIR at it
  (stores read config.DATA_DIR when they are constructed);
- `set_constant(name, value)` patches a module-level constant in every translatebot module holding a copy
  (modules import constants by value, e.g. OWNER_USER_ID, RANGE_QUEUE_MAX).
Fixtures from task 4 (tests/fakes/fixtures.py) are loaded here so every test folder can use them.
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
    "MAX_CONTEXT_TOKENS", "DETECTION_TARGET_CONFIDENCE", "MIN_TEXT_LENGTH", "MAX_CONTEXT_MESSAGES",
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
from fakes.fixtures import *  # noqa: E402,F401,F403  (task 4's shared fixtures, e.g. fake_model)

_errors = config.load_config()
assert not _errors, f"fixture config does not load: {_errors}"

# Import the whole package now, so set_constant / the per-test ENV_FILE reach every module's copy.
import importlib  # noqa: E402
import pkgutil  # noqa: E402
import translatebot  # noqa: E402

for _info in pkgutil.walk_packages(translatebot.__path__, "translatebot."):
    importlib.import_module(_info.name)

# The bot builds its one language detector in setup_hook (task 38), which tests don't run; build it once here.
importlib.import_module("translatebot.text").build_language_detector()


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _fresh_cfg():
    """Every test starts from the fixture configuration, whatever an earlier test changed."""
    saved = dict(vars(config.cfg))
    yield
    vars(config.cfg).clear()
    vars(config.cfg).update(saved)


def _patch_everywhere(monkeypatch, name, value):
    patched = 0
    for module_name, module in list(sys.modules.items()):
        if module_name.startswith("translatebot") and module is not None and name in vars(module):
            monkeypatch.setattr(module, name, value)
            patched += 1
    if not patched:
        raise AttributeError(f"no translatebot module defines {name}")


@pytest.fixture
def set_constant(monkeypatch):
    """set_constant("RANGE_QUEUE_MAX", 1): patch the constant in every loaded translatebot module, undone after the test."""
    return lambda name, value: _patch_everywhere(monkeypatch, name, value)


@pytest.fixture(autouse=True)
def _private_env_file(tmp_path, monkeypatch):
    target = tmp_path / "env.test"
    shutil.copy(FIXTURES / "env.test", target)
    _patch_everywhere(monkeypatch, "ENV_FILE", target)
    return target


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
