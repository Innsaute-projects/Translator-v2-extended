"""Contract snapshots: commands, prompts and storage shapes must match tests/snapshots/contract.json
unless the exact item is approved in tasks/approved-changes/*.tsv."""
import difflib
import json
from pathlib import Path

import pytest

from helpers.approvals import load_approvals
from snapshots.collect import collect

FROZEN = Path(__file__).with_name("contract.json")


@pytest.mark.parametrize("kind", ["command", "prompt", "store"])
def test_contract_snapshot(kind, make_bot):
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))[kind]
    current = collect(make_bot)[kind]
    rows = load_approvals()
    problems = []
    used = set()
    for key in sorted(set(frozen) | set(current)):
        if frozen.get(key) == current.get(key):
            continue
        scenario, item = key.split("|", 1)
        matching = [r for r in rows if r[0] == kind and r[2] == item and r[1] in ("*", scenario)]
        if matching:
            used.update(matching)
            continue
        old = json.dumps(frozen.get(key), indent=1, sort_keys=True, ensure_ascii=False).splitlines()
        new = json.dumps(current.get(key), indent=1, sort_keys=True, ensure_ascii=False).splitlines()
        diff = "\n".join(list(difflib.unified_diff(old, new, "frozen", "current", lineterm=""))[:40])
        problems.append(f"{kind} {scenario} {item} changed without approval:\n{diff}")
    stale = [r for r in rows if r[0] == kind and r not in used]
    problems += [f"stale approval (no such change any more; archive it): {r}" for r in stale]
    assert not problems, "\n\n".join(problems)


def test_write_snapshot(make_bot):
    """Only with UPDATE_SNAPSHOTS=1 (scripts/update-snapshots.sh): rewrite the frozen copy from the current code."""
    import os
    if os.environ.get("UPDATE_SNAPSHOTS") != "1":
        pytest.skip("set UPDATE_SNAPSHOTS=1 to rewrite contract.json")
    FROZEN.write_text(json.dumps(collect(make_bot), indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
