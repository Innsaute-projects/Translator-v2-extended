# Task 1 report: split foundation modules

Files changed:
- translatebot/text.py, prompts.py, cache.py, context.py (stubs replaced with baseline code)
- translatebot/stores/base.py, guild.py, usage.py (stubs replaced; base.py uses config.DATA_DIR per the split rule)
- tasks/findings/split-notes-task-1.md (no issues noticed)
- tasks/scope/task-1.txt (check-scope output)

Done-check results:
- check-verbatim.py on the seven modules: PASS, all OK
- pyflakes on the seven files: no output (clean)
- scripts/check.sh: PASS (6 passed, 1 skipped)
- scripts/check-seams.sh: PASS (21 passed)
- scripts/check-scope.sh --label task-1: UNCHANGED (69 areas probed)

Notes for other tasks:
- Imports were generated from tests/seams/module_map.json and the baseline import lines 9-31; the layering order holds.
- scripts/setup.sh was run to create the .venv symlink in this worktree.
- Commit: f5c927e (code and findings/scope); this report is committed separately.
