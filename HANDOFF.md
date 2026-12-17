# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Multi-server build done (tasks 26-32 merged): check 1125 PASS + 38 xfail, seams PASS, scope UNCHANGED vs `baseline` = ad36f30.
**In flight:** none; worktrees removed.
**Open:** wave-2 candidates: LOG-1 (duplicate log lines), unreachable server log channel falls back to global (task 32 note). D8 needs the language list (wave 3).
**Next:** plan wave 2 (wrong-result list in tasks/bugs/INDEX.md + LOG-1 + log-channel fallback) and settle its choices with the user.
**Read first:** tasks/triage.md, tasks/proposals/multi-server.md, tasks/bugs/INDEX.md, decisions.md (2026-12-15 lines), plan.md tasks 18-25, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking. Wave fixes: hunt tests lose their @finding marker in place; new tests go in tests/regress/.
