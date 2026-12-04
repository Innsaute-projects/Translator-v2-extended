#!/usr/bin/env bash
# Seam checks: one test per contract that crosses a task boundary. Orchestrator runs it at each merge.
# Same output convention as check.sh; full output in .check/seams.txt.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p .check
exec 9>/tmp/translator-check.lock
flock 9
.venv/bin/python -m pytest -q -rfE --tb=short tests/seams "$@" > .check/seams.txt 2>&1
status=$?
grep -E '^(FAILED|ERROR) ' .check/seams.txt
summary="$(grep -E 'passed|failed|error' .check/seams.txt | tail -1)"
if [ $status -eq 0 ]; then echo "PASS  ($summary)"; else echo "FAIL  ($summary)  full output: .check/seams.txt"; exit 1; fi
