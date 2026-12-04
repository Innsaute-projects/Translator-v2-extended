"""Kickoff helper: derive the module map (top-level name -> module) from the baseline main.py.

Usage: python scripts/dev/module_map.py <baseline main.py>  -> prints JSON {module: [names]}
The committed result is tests/seams/module_map.json, which is the contract; this script only
documents how it was produced.
"""
import ast
import json
import sys

# (first line of the range, module). A statement belongs to the last range starting at or before it.
RANGES = [
    (1, "translatebot.config"),
    (233, "translatebot.text"),
    (337, "translatebot.prompts"),
    (405, "translatebot.cache"),
    (482, "translatebot.stores.base"),
    (516, "translatebot.stores.guild"),
    (705, "translatebot.stores.usage"),
    (813, "translatebot.context"),
    (897, "translatebot.api.parsing"),
    (1062, "translatebot.api.keys"),
    (1133, "translatebot.api.client"),
    (1327, "translatebot.bot.batching"),
    (1365, "translatebot.bot.embeds"),
    (1400, "translatebot.bot.core"),
    (1862, "translatebot.commands.helpers"),
    (1971, "translatebot.commands"),
    (2639, "translatebot.app"),
]


def module_for(line):
    return [m for start, m in RANGES if start <= line][-1]


def names(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


if __name__ == "__main__":
    tree = ast.parse(open(sys.argv[1], encoding="utf-8").read())
    out = {}
    for node in tree.body:
        start = node.decorator_list[0].lineno if getattr(node, "decorator_list", None) else node.lineno
        for name in names(node):
            out.setdefault(module_for(start), []).append(name)
    print(json.dumps(out, indent=1))
