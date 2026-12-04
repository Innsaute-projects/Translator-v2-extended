"""The CM differential probes (tests/diff/probes_pin_cm.py) run cleanly on the current layout and see real answers."""
import asyncio
import importlib
import importlib.util
import json
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2]


def _ns():
    where = {name: module for module, names in json.loads((TESTS / "seams" / "module_map.json").read_text()).items()
             for name in names}

    def ns(name):
        return getattr(importlib.import_module(where[name]), name)

    def build_bot():
        bot = ns("TranslateBot")()
        ns("register_commands")(bot)
        return bot

    ns.build_bot = build_bot
    ns.run = asyncio.run
    return ns


def _probes():
    spec = importlib.util.spec_from_file_location("_probes_pin_cm", TESTS / "diff" / "probes_pin_cm.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROBES


def test_every_probe_returns_answers(data_dir):
    ns = _ns()
    for area, probe in _probes().items():
        value = probe(ns)
        if area.endswith("/*"):
            assert set(value) == {"is_owner", "is_admin", "_can_read", "_on_demand_note", "_readable_channel"}, area
            assert value["is_owner"] == [True, True, False, False, False, False]
            assert (206, 3000, None) in value["_readable_channel"]
            assert (100, 3100, 3100) in value["_readable_channel"]
            continue
        replies = value["replies"]
        assert replies, area
        for name, _guild, _user, sent, error in replies:
            assert sent, f"{area}: {name} sent nothing"
            assert error == "None", f"{area}: {name} raised {error}"
