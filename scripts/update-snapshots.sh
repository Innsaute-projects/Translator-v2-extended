#!/usr/bin/env bash
# Orchestrator only, after an approved change (decisions.md) is merged: rewrite tests/snapshots/contract.json from
# the current code, then archive every approval row to tasks/approved-changes/applied/<date>-<file> (no longer loaded).
set -euo pipefail
cd "$(dirname "$0")/.."
UPDATE_SNAPSHOTS=1 .venv/bin/python -m pytest -q tests/snapshots -k test_write_snapshot
mkdir -p tasks/approved-changes/applied
for f in tasks/approved-changes/*.tsv; do
  [ -e "$f" ] || continue
  git mv "$f" "tasks/approved-changes/applied/$(date +%F)-$(basename "$f")" 2>/dev/null || mv "$f" "tasks/approved-changes/applied/$(date +%F)-$(basename "$f")"
  echo "archived $f"
done
git status --short -- tests/snapshots tasks/approved-changes
