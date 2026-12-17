# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Contract v2 approved 2026-12-17; multi-server build tasks 26-32 in plan.md. Batch M1 (task 26 alone) base 95ac3e3. `baseline` = 451d9c6.
**In flight:** task 26 (task-owner, opus, own worktree; path in its `launched` log line).
**Open:** D1-D7 and Q1-Q12 answered 2026-12-17 (decisions.md); D1 per-user override shape goes into contract v2. D8 needs the language list (wave 3). New finding LOG-1 (duplicate log lines) queued for wave 2 (tasks/bugs/INDEX.md).
**Next:** verify task 26 when it logs built (verifier, opus); merge; check/seams/scope (must be UNCHANGED); then add RANGE_QUEUE_PER_GUILD, GLOSSARY_MAX_TERMS, GLOSSARY_MAX_TERM_CHARS, ON_DEMAND_COOLDOWN to config.py + module map; launch M2 (tasks 27-31).
**Read first:** tasks/triage.md, tasks/proposals/multi-server.md, tasks/bugs/INDEX.md, decisions.md (2026-12-15 lines), plan.md tasks 18-25, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking. Wave fixes: hunt tests lose their @finding marker in place; new tests go in tests/regress/.
