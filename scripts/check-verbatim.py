#!/usr/bin/env python3
"""check-verbatim: prove the split moved code without changing it (tasks 1-3 only; meaningless after cleanup).

    .venv/bin/python scripts/check-verbatim.py [module ...]      (default: every module in the module map)

For each module, everything except the module docstring and top-level import statements must equal the
baseline line range it came from (blank lines ignored, trailing spaces ignored). The only allowed deviation is
the JsonStore path line (plan.md, "The split rule"). The command groups are compared as the concatenated bodies
of each group file's register(bot), in the plan's order, against the body of the original register_commands.
Prints one line per module (OK / STUB / DIFF + diff) and a final PASS or FAIL.
"""
import ast
import difflib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "dev"))
from module_map import RANGES  # noqa: E402

GROUPS = ["admin", "apikey", "ask", "moderation", "glossary", "translate"]
ALLOWED = {"translatebot.stores.base": [("BASE_DIR / self.filename", "config.DATA_DIR / self.filename")]}
SKIP = {"translatebot.config"}  # written at kickoff, with documented deviations


def norm(lines):
    return [line.rstrip() for line in lines if line.strip()]


def baseline():
    text = subprocess.run(["git", "-C", str(ROOT), "show", "baseline-original:main.py"], capture_output=True, text=True, check=True).stdout
    return text.split("\n"), ast.parse(text)


def spans(tree):
    out = {}
    for node in tree.body:
        start = node.decorator_list[0].lineno if getattr(node, "decorator_list", None) else node.lineno
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.If)) or start < 33:
            continue
        module = [m for s, m in RANGES if s <= start][-1]
        a, b = out.get(module, (10**9, 0))
        out[module] = (min(a, start), max(b, node.end_lineno))
    return out


def module_body(path):
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    body = [n for n in ast.parse(text).body
            if not isinstance(n, (ast.Import, ast.ImportFrom))
            and not (isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant) and isinstance(n.value.value, str))]
    if not body:
        return []
    first = body[0].decorator_list[0].lineno if getattr(body[0], "decorator_list", None) else body[0].lineno
    return lines[first - 1:]


def register_body(path):
    """Lines of the top-level def register(bot) body, including decorators and comments above its first statement."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef) and node.name == "register":
            body = node.body
            if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and len(body) > 1:
                body = body[1:]  # a docstring on register() is allowed
            first = body[0].decorator_list[0].lineno if getattr(body[0], "decorator_list", None) else body[0].lineno
            header_end = node.body[0].end_lineno if body is not node.body else node.lineno
            while first - 1 > header_end and (not lines[first - 2].strip() or lines[first - 2].strip().startswith("#")):
                first -= 1
            return lines[first - 1:node.end_lineno]
    raise ValueError(f"{path} has no top-level def register(bot)")


def path_of(module):
    rel = module.replace(".", "/")
    return ROOT / (rel + "/__init__.py" if (ROOT / rel).is_dir() else rel + ".py")


def compare(name, want, got):
    if want == got:
        return f"OK    {name}"
    diff = "\n".join(list(difflib.unified_diff(want, got, "baseline", "current", lineterm="", n=1))[:40])
    return f"DIFF  {name}\n{diff}"


def main(argv):
    src, tree = baseline()
    ranges = spans(tree)
    modules = argv or [m for m in json.loads((ROOT / "tests/seams/module_map.json").read_text()) if m not in SKIP]
    results = []
    for module in modules:
        path = path_of(module)
        if "STUB (kickoff)" in path.read_text(encoding="utf-8"):
            results.append(f"STUB  {module}")
            continue
        a, b = ranges[module]
        if module == "translatebot.commands":
            want = norm(src[a:b])  # body of register_commands: the line after its def through its end
            try:
                got = norm(sum((register_body(ROOT / "translatebot/commands" / f"{g}.py") for g in GROUPS), []))
            except (OSError, ValueError) as exc:
                results.append(f"DIFF  {module}\n{exc}")
                continue
            results.append(compare(f"{module} (register bodies, in group order)", want, got))
            continue
        want = "\n".join(src[a - 1:b])
        for old, new in ALLOWED.get(module, []):
            want = want.replace(old, new)
        results.append(compare(module, norm(want.split("\n")), norm(module_body(path))))
    print("\n".join(results))
    failed = any(r.startswith("DIFF") for r in results)
    print("FAIL" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
