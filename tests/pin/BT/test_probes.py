"""The BT differential probes (tests/diff/probes_pin_bt.py) must run without raising, so check-scope compares values."""
import asyncio
import importlib
import importlib.util
import json
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[2]


def _probes():
    spec = importlib.util.spec_from_file_location("_probes_pin_bt", TESTS / "diff" / "probes_pin_bt.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROBES


@pytest.mark.parametrize("area", sorted(_probes()))
def test_probe_runs(area, make_bot):
    where = {name: module for module, names in json.loads((TESTS / "seams" / "module_map.json").read_text()).items()
             for name in names}

    def ns(name):
        return getattr(importlib.import_module(where[name]), name)
    ns.build_bot = make_bot
    ns.run = asyncio.run
    value = _probes()[area](ns)
    assert "RAISES" not in repr(value)
    if area.endswith("/*"):
        assert isinstance(value, dict) and value
