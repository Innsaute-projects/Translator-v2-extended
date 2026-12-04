#!/usr/bin/env bash
# Orchestrator only, after the change is approved (decisions.md) and merged: rewrite tests/snapshots/contract.json
# from the current code, then empty tasks/approved-changes/ of the rows it covered.
set -euo pipefail
cd "$(dirname "$0")/.."
UPDATE_SNAPSHOTS=1 .venv/bin/python -m pytest -q tests/snapshots -k test_write_snapshot
git diff --stat -- tests/snapshots/contract.json
