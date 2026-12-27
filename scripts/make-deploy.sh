#!/usr/bin/env bash
# Build discord-bot/: only what a host (e.g. Wispbyte) needs to run the bot. No tests, records, secrets or live data.
# Re-run after every change; the folder is generated (git-ignored), so edit the real files, never the copy.
#   scripts/make-deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
out=discord-bot
if [ -e "$out" ] && [ ! -f "$out/.generated" ]; then
  echo "$out exists and was not made by this script; not touching it" >&2; exit 1
fi
rm -rf "$out"
mkdir -p "$out"
cp main.py requirements.txt .env.example LICENSE "$out/"
# the package, without caches
tar --exclude='__pycache__' --exclude='*.pyc' -cf - translatebot | tar -xf - -C "$out"
touch "$out/.generated"
echo "built $out/ ($(find "$out" -type f -name '*.py' | wc -l) Python files)"
