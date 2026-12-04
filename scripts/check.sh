#!/usr/bin/env bash
# The behaviour gate. PASS means nothing is broken.
#   scripts/check.sh                 every test under tests/ except tests/seams and tests/diff
#   scripts/check.sh <path|-k expr>  a subset (arguments go to pytest)
# Prints only failures and a final PASS or FAIL line; full output in .check/last.txt of this checkout.
# Takes a machine-wide lock, so parallel agents queue instead of overloading the machine.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p .check
exec 9>/tmp/translator-check.lock
flock 9
if [ $# -eq 0 ]; then set -- tests --ignore=tests/seams --ignore=tests/diff; fi
.venv/bin/python -m pytest -q -rfE --tb=short "$@" > .check/last.txt 2>&1
status=$?
grep -E '^(FAILED|ERROR) ' .check/last.txt
summary="$(grep -E '^[0-9]+ (passed|failed|error|skipped|xfailed|deselected)|^no tests ran|passed|failed' .check/last.txt | tail -1)"
case $status in
  0) echo "PASS  ($summary)";;
  5) echo "PASS  (no tests collected)";;
  *) [ -z "$(grep -E '^(FAILED|ERROR) ' .check/last.txt)" ] && tail -15 .check/last.txt
     echo "FAIL  ($summary)  full output: .check/last.txt"; exit 1;;
esac
