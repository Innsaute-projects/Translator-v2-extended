"""One side of check-scope. Run in a fresh interpreter: python -s -P side.py <tree root> <tests dir> <out.json>

Loads the bot from <tree root> (either the single-file original, main.py, or the translatebot/ package with its
tests/seams/module_map.json), runs every probe in <tests dir>/diff/probes_*.py and writes {area: repr} as JSON.
Probes call ns("<original top-level name>") so the same probe works on both layouts.
"""
import asyncio
import importlib
import importlib.util
import json
import sys
from pathlib import Path

tree, tests_dir, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path[:0] = [str(tree), str(tests_dir)]

map_file = tree / "tests" / "seams" / "module_map.json"
if (tree / "translatebot").is_dir() and map_file.exists():
    where = {name: module for module, names in json.loads(map_file.read_text()).items() for name in names}
else:
    where = {}


def ns(name):
    if not where:
        return getattr(importlib.import_module("main"), name)
    if name not in where:
        raise LookupError(f"{name} is not in this tree's module map")
    return getattr(importlib.import_module(where[name]), name)


def build_bot():
    """A TranslateBot built offline with every command registered (data comes from the side's data dir)."""
    bot = ns("TranslateBot")()
    ns("register_commands")(bot)
    return bot


ns.build_bot = build_bot
ns.run = lambda coroutine: asyncio.run(coroutine)

errors = ns("load_config")()
if where and hasattr(importlib.import_module("translatebot.text"), "build_language_detector"):
    importlib.import_module("translatebot.text").build_language_detector()  # task 38: the bot does it in setup_hook
results = {}
for probe_file in sorted((tests_dir / "diff").glob("probes_*.py")):
    spec = importlib.util.spec_from_file_location(f"_probes_{probe_file.stem}", probe_file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for area, probe in module.PROBES.items():
        try:
            value = probe(ns)
        except Exception as exc:  # a raised error is a behaviour too
            value = f"RAISES {type(exc).__name__}: {exc}"
        expanded = ({area[:-1] + str(sub): v for sub, v in value.items()}
                    if area.endswith("/*") and isinstance(value, dict) else {area: value})
        for key, item in expanded.items():
            if key in results:
                raise SystemExit(f"duplicate probe area {key!r} (in {probe_file.name}); suffix hunter areas, e.g. '[tx]'")
            results[key] = repr(item)
results["harness:load_config"] = repr(errors)
out_path.write_text(json.dumps(results, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
