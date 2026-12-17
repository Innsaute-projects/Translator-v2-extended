# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. M1+M2 (tasks 26-31) merged; `baseline` = ad36f30 (older: baseline-v4 = 451d9c6, -v3, -v2, -original). Batch M3 (task 32 alone).
**In flight:** task 32 (task-owner, own worktree; path in its `launched` log line).
**Open:** D1-D7 and Q1-Q12 answered 2026-12-17 (decisions.md); D1 per-user override shape goes into contract v2. D8 needs the language list (wave 3). New finding LOG-1 (duplicate log lines) queued for wave 2 (tasks/bugs/INDEX.md).
**Next:** verify task 32; merge; findings it files (MS-n) go to the user; then wave 2 (incl. LOG-1).
**Read first:** tasks/triage.md, tasks/proposals/multi-server.md, tasks/bugs/INDEX.md, decisions.md (2026-12-15 lines), plan.md tasks 18-25, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking. Wave fixes: hunt tests lose their @finding marker in place; new tests go in tests/regress/.
