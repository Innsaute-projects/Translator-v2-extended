# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Contract v2 in force. M1 (task 26) merged 61bad02. Batch M2 (tasks 27-31, parallel) base b2d6800. `baseline` = 451d9c6.
**In flight:** tasks 27-31 (task-owners, own worktrees; paths in their `launched` log lines).
**Open:** D1-D7 and Q1-Q12 answered 2026-12-17 (decisions.md); D1 per-user override shape goes into contract v2. D8 needs the language list (wave 3). New finding LOG-1 (duplicate log lines) queued for wave 2 (tasks/bugs/INDEX.md).
**Next:** verify each of 27-31 as it logs built (opus verifier for 27, 28); merge in task order; seams: translate.py split 27/29, claim_on_demand 27/29, guild_config.py 27/28, test_settings.py 27/28; then ask the user to move baseline; then task 32.
**Read first:** tasks/triage.md, tasks/proposals/multi-server.md, tasks/bugs/INDEX.md, decisions.md (2026-12-15 lines), plan.md tasks 18-25, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking. Wave fixes: hunt tests lose their @finding marker in place; new tests go in tests/regress/.
