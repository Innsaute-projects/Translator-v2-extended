"""The CM hunt probes (tests/diff/probes_cm.py) run on the current layout and see the behaviour they were written for."""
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
    spec = importlib.util.spec_from_file_location("_probes_cm", TESTS / "diff" / "probes_cm.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROBES


def _run_all():
    ns = _ns()
    return {area: probe(ns) for area, probe in _probes().items()}


def test_every_cm_probe_returns_real_answers(data_dir):
    # Probes return a value instead of raising; side.py turns a raise into "RAISES ...", which hides a broken probe.
    out = _run_all()
    assert len(out) == 5

    moderation = out["translatebot/commands/moderation.py:register[cm]"]
    names = [name for name, _sent, _error in moderation["replies"]]
    assert names == ["autotranslate mute", "autotranslate mute", "autotranslate list"]
    assert all(sent for _name, sent, _error in moderation["replies"])

    glossary = out["translatebot/commands/glossary.py:register[cm]"]
    assert glossary["terms"][0] >= 30 and len(glossary["replies"]) == 3

    links = out["translatebot/commands/helpers.py+translate.py:links[cm]/*"]
    assert set(links) == {"_readable_channel", "_fetch_range", "translate message"}
    assert (205, 3101) in links["_readable_channel"]  # the admin path works, so the probe reaches the thread
    assert links["_fetch_range"][0] == [] and "same channel" in links["_fetch_range"][1][-1][1]  # BH-CM-6: refused

    note = out["translatebot/commands/ask.py:_channel_history_note[cm]"]
    assert isinstance(note, str) and "<channel_history>" in note

    config_replies, values = out["translatebot/commands/admin.py:config_command[cm]"]
    assert len(config_replies) == 2 and len(values) == 2
