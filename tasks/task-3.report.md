# Task 3 report: split the commands

Approach: extracted baseline lines with a short Python script (no retyping), wrote a docstring and an import block per file, derived imports from pyflakes and `tests/seams/module_map.json`.

Built:
- `translatebot/commands/helpers.py` (baseline 1867-1969), `admin|apikey|ask|moderation|glossary|translate.py` each with `register(bot: TranslateBot) -> None` holding the baseline ranges at original indentation.
- `commands/__init__.py`: `register_commands` calls the six `register` functions in the original order.
- `translatebot/app.py`: `main()` (2639-2647).
- `tasks/findings/split-notes-task-3.md`: three notes, nothing fixed.

Checks (all in this worktree, final state):
- `check-verbatim.py translatebot.commands.helpers translatebot.commands translatebot.app`: all OK, PASS.
- `scripts/check.sh`: PASS (6 passed, 1 skipped). `scripts/check-seams.sh`: PASS (21 passed).
- `scripts/check-scope.sh --label task-3`: UNCHANGED (69 areas).
- pyflakes clean on `commands/` and `app.py`; largest file `translate.py` is 233 lines (< 250).
- No tests updated; no approved-changes rows.

Scope: only Owns files plus `tasks/scope/task-3.txt` (check-scope output).

Assumptions: no closure is shared across command groups (pyflakes shows no undefined names), so no `question` was needed. Constants are imported by value from `translatebot.config` as in the contract (e.g. `TOKEN`, `MASTER_PASSWORD`, `ENV_FILE`), matching the original module-level reads.

Open issues: none. `translatebot._legacy` is not imported by any of my files.
