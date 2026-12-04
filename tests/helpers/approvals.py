"""Approved contract-snapshot changes: tasks/approved-changes/*.tsv.

Columns (tab-separated): kind, scenario or *, exact item, decisions.md line. Lines starting with # are comments.
An approval matches one exact (kind, item) pair, and the scenario exactly unless it is *. Never a substring.
"""
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent


def load_approvals(root: Path = ROOT) -> List[Tuple[str, str, str, str]]:
    rows = []
    for path in sorted((root / "tasks" / "approved-changes").glob("*.tsv")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 4 or not all(p.strip() for p in parts):
                raise ValueError(f"{path.name}:{number}: need 4 non-empty tab-separated columns, got {parts!r}")
            rows.append(tuple(p.strip() for p in parts))
    return rows


def is_approved(kind: str, scenario: str, item: str, rows=None) -> bool:
    rows = load_approvals() if rows is None else rows
    return any(k == kind and i == item and s in ("*", scenario) for k, s, i, _ in rows)
