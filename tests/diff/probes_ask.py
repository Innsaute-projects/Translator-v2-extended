"""Differential probes for the per-user /ask system prompts (task 16).

Same offline fake Discord as probes_pin_cm: each probe returns what the bot answered and what it saved. On the
baseline the new `system` option and the non-owner /asksystem answers differ, which is what check-scope reports.
"""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_probes_ask_shared", Path(__file__).with_name("probes_pin_cm.py"))
_shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_shared)


def _asksystem(ns):
    ana = {"user": lambda world: world.users[201]}
    return _shared._script(ns, [
        ("asksystem", None, 201, None, {"prompt": "Ana's own."}),
        ("askallow", None, 100, None, {**ana, "system": True}),
        ("asksystem", None, 201, None, {"prompt": "Ana's own."}),
        ("asksystem", None, 201, None, {}),
        ("asksystem", None, 100, None, {"prompt": "Owner default."}),
        ("asksystem", None, 201, None, {"prompt": "reset"}),
        ("askaccess", None, 100, None, {}),
        ("askaccess", None, 100, None, {"enabled": False}),
        ("asksystem", None, 201, None, {"prompt": "again"}),
        ("askallow", None, 100, None, {**ana, "system": False}),
        ("askallow", None, 100, None, {**ana, "remove": True}),
    ])


PROBES = {
    "translatebot/commands/ask.py:register[ask]": _asksystem,
}
