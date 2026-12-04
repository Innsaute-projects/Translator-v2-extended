#!/usr/bin/env bash
# Candidate dead code in translatebot/ (cleanup tasks 6-9). Candidates only: confirm each by grep before proposing.
# Discord entry points (event handlers, decorated commands, intents flags) are filtered out as false positives.
#   scripts/find-unused.sh [path ...]     default: translatebot/
cd "$(dirname "$0")/.."
[ $# -eq 0 ] && set -- translatebot/
.venv/bin/vulture "$@" --min-confidence 60 --exclude "translatebot/_legacy.py" \
  --ignore-decorators "@bot.tree.*,@*.command,@*.error,@app_commands.*,@*.autocomplete" \
  --ignore-names "on_*,setup_hook,seed,message_content,members" || true
