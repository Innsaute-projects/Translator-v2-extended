#!/usr/bin/env bash
# Where does behaviour differ from the baseline? Never fails; judging intent is the reviewer's job.
#   scripts/check-scope.sh --label <name> [--base <git ref>]   (default base: the tag `baseline`)
# Writes tasks/scope/<name>.txt (one CHANGED line per area, last line UNCHANGED or CHANGED n areas).
cd "$(dirname "$0")/.."
exec 9>/tmp/translator-check.lock
flock 9
.venv/bin/python tests/diff/run_scope.py "$@" || echo "check-scope: harness error (exit $?); see output above"
exit 0
