"""The differential probes in tests/diff/probes_pin_tx.py must run cleanly on the current package.

A probe that raised would be compared as "RAISES ..." on both sides and hide a typo in the probe itself.
"""
import importlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _ns():
    module_map = json.loads((ROOT / "tests" / "seams" / "module_map.json").read_text())
    where = {name: module for module, names in module_map.items() for name in names}

    def ns(name):
        return getattr(importlib.import_module(where[name]), name)

    return ns


def test_probes_run_without_raising_and_are_not_empty():
    spec = importlib.util.spec_from_file_location("_probes_pin_tx", ROOT / "tests" / "diff" / "probes_pin_tx.py")
    probes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probes)
    ns = _ns()
    for area, probe in probes.PROBES.items():
        value = probe(ns)
        assert value, area
        if area.endswith("/*"):
            assert all(sub_value not in (None, [], {}) for sub_value in value.values()), area
