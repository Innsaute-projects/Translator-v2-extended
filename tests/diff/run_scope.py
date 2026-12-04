"""check-scope: where does the current checkout behave differently from a baseline ref? Never fails.

    python tests/diff/run_scope.py --label <name> [--base <git ref, default: baseline>]

Writes tasks/scope/<label>.txt: one line per changed area ("CHANGED <area>  diff: <path>") and a last line
"UNCHANGED" or "CHANGED n areas". Full per-area diffs go to tasks/scope/<label>/. Areas are
"<file>:<function>" in the current layout, so they can be compared with a task's Owns line.
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TESTS = ROOT / "tests"
FIXTURES = ROOT / "fixtures"


def prepare(tree: Path, scratch: Path) -> dict:
    """Give a tree the fixture data and env, for either layout. Returns the subprocess environment."""
    data = scratch / "data"
    shutil.copytree(FIXTURES / "data", data)
    shutil.copy(FIXTURES / "env.test", scratch / "env.test")
    for item in (FIXTURES / "data").iterdir():  # single-file layout reads its data next to main.py
        shutil.copy(item, tree / item.name)
    shutil.copy(FIXTURES / "env.test", tree / ".env")
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(scratch), "LANG": "C.UTF-8",
            "PYTHONHASHSEED": "0", "TRANSLATOR_ENV_FILE": str(scratch / "env.test"), "TRANSLATOR_DATA_DIR": str(data)}


def run_side(tree: Path, scratch: Path, out: Path) -> dict:
    env = prepare(tree, scratch)
    proc = subprocess.run([sys.executable, "-s", "-P", str(TESTS / "diff" / "side.py"), str(tree), str(TESTS), str(out)],
                          cwd=scratch, env=env, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not out.exists():
        return {"harness:side": f"side crashed (exit {proc.returncode}):\n{proc.stderr[-4000:]}"}
    return json.loads(out.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--base", default="baseline")
    args = parser.parse_args()
    label = re.sub(r"[^A-Za-z0-9._-]", "_", args.label)
    out_dir = ROOT / "tasks" / "scope"
    detail = out_dir / label
    shutil.rmtree(detail, ignore_errors=True)
    detail.mkdir(parents=True)

    with tempfile.TemporaryDirectory(prefix="check-scope-") as tmp:
        tmp = Path(tmp)
        base_tree, cur_tree = tmp / "base", tmp / "current"
        base_tree.mkdir()
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", args.base], capture_output=True, check=True).stdout
        (tmp / "base.tar").write_bytes(archive)
        with tarfile.open(tmp / "base.tar") as tar:
            tar.extractall(base_tree, filter="data")
        shutil.copytree(ROOT, cur_tree, ignore=shutil.ignore_patterns(
            ".git", ".venv", "data", ".env", "tasks", ".check", "__pycache__", ".claude"))
        (tmp / "s_base").mkdir()
        (tmp / "s_cur").mkdir()
        base = run_side(base_tree, tmp / "s_base", tmp / "base.json")
        cur = run_side(cur_tree, tmp / "s_cur", tmp / "cur.json")

    lines = []
    for area in sorted(set(base) | set(cur)):
        if base.get(area) == cur.get(area):
            continue
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", area)[:150]
        diff = difflib.unified_diff(str(base.get(area, "<absent>")).splitlines(), str(cur.get(area, "<absent>")).splitlines(),
                                    f"{args.base}", "current", lineterm="")
        (detail / f"{safe}.diff").write_text("\n".join(diff) + "\n", encoding="utf-8")
        lines.append(f"CHANGED {area}  diff: tasks/scope/{label}/{safe}.diff")
    lines.append(f"CHANGED {len(lines)} areas" if lines else "UNCHANGED")
    report = out_dir / f"{label}.txt"
    report.write_text(f"# base {args.base}, {len(set(base) | set(cur))} areas probed\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(report.read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
