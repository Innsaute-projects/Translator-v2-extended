"""Seam checks (orchestrator-owned; run with scripts/check-seams.sh at each merge, not by owners).
Each test pins one contract from plan.md that crosses a task boundary. They pass against the kickoff stubs
and must still pass once the real modules replace them."""
import importlib
import inspect
import json
import pkgutil
from pathlib import Path

import pytest

import translatebot
from translatebot import config

MAP = json.loads(Path(__file__).with_name("module_map.json").read_text(encoding="utf-8"))
COMMAND_NAMES = {
    "Translate", "apikey", "ask", "askaccess", "askallow", "askreset", "asksystem", "autotranslate", "config",
    "glossaryadd", "glossarylist", "glossaryremove", "notme", "notmelist", "password", "stats", "status",
    "translate", "translatelock", "translatemute", "translaterange", "translateto", "translateunmute",
}


def _all_modules():
    for info in pkgutil.walk_packages(translatebot.__path__, "translatebot."):
        if not info.name.endswith("._legacy"):  # the temporary kickoff module (task 5 deletes it)
            yield importlib.import_module(info.name)


@pytest.mark.parametrize("module", sorted(MAP))
def test_module_map(module):
    """Contract: module map. Every top-level name of the original lives at its mapped module, same name."""
    mod = importlib.import_module(module)
    missing = [name for name in MAP[module] if not hasattr(mod, name)]
    assert not missing, f"{module} lacks {missing}"
    if "STUB (kickoff)" in (inspect.getdoc(mod) or ""):
        return  # still re-exporting from _legacy; identity is checked once the real code lands
    elsewhere = [f"{name} (defined in {getattr(mod, name).__module__})" for name in MAP[module]
                 if (inspect.isfunction(getattr(mod, name)) or inspect.isclass(getattr(mod, name)))
                 and getattr(mod, name).__module__ != module]
    assert not elsewhere, f"{module} re-exports instead of defining: {elsewhere}"


def test_single_config_objects():
    """Contract: one cfg, one logger. No module holds its own copy."""
    for mod in _all_modules():
        if hasattr(mod, "cfg"):
            assert mod.cfg is config.cfg, mod.__name__
        if hasattr(mod, "logger"):
            assert mod.logger is config.logger, mod.__name__
        if hasattr(mod, "SETTINGS"):
            assert mod.SETTINGS is config.SETTINGS, mod.__name__


def test_stores_read_data_dir_at_construction(data_dir):
    """Contract: stores resolve translatebot.config.DATA_DIR when constructed (tests redirect it)."""
    from translatebot.stores.guild import GlossaryStore
    from translatebot.api.keys import ApiKeyStore
    assert GlossaryStore().path == data_dir / "glossary.json"
    assert ApiKeyStore().path == data_dir / "api_keys.json"


def test_entrypoint_and_registration(make_bot):
    """Contract: main.py -> translatebot.app.main; translatebot.commands.register_commands(bot) registers every command."""
    import main as root_main
    from translatebot import app, commands
    assert root_main.main is app.main
    assert list(inspect.signature(commands.register_commands).parameters) == ["bot"]
    bot = make_bot()
    assert {c.name for c in bot.tree.get_commands()} == COMMAND_NAMES


def test_bot_store_attributes(make_bot):
    """Contract: the attribute names on TranslateBot that commands (task 3) use for shared state."""
    bot = make_bot()
    for name in ("keys", "api", "auth", "auto_translate", "glossary", "notme", "mute", "stats", "ask_config",
                 "command_sync", "cache", "revision", "ask_history", "password_cooldowns", "range_cooldowns",
                 "range_queue_size"):
        assert hasattr(bot, name), name
