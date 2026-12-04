#!/usr/bin/env bash
# Prepare a checkout (the main one or a fresh agent worktree). Idempotent; every agent runs it first.
# One shared virtualenv lives in the MAIN checkout's .venv; worktrees get a symlink to it.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
common="$(git -C "$here" rev-parse --path-format=absolute --git-common-dir)"
main="$(dirname "$common")"
if [ ! -x "$main/.venv/bin/python" ]; then
  python3 -m venv "$main/.venv"
fi
stamp="$main/.venv/.requirements.sha"
want="$(cat "$here/requirements.txt" "$here/requirements-dev.txt" | sha256sum | cut -d' ' -f1)"
if [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  exec 9>/tmp/translator-setup.lock; flock 9
  "$main/.venv/bin/pip" install -q -r "$here/requirements-dev.txt"
  echo "$want" > "$stamp"
fi
if [ "$here" != "$main" ] && [ ! -e "$here/.venv" ]; then
  ln -s "$main/.venv" "$here/.venv"
fi
echo "setup OK ($here)"
