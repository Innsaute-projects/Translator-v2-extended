# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Wave 1 (tasks 18-25) done and merged: check 944 PASS + 48 xfail, seams PASS, snapshots current. `baseline` = 451d9c6 (moved 2026-12-15, scope UNCHANGED); older: `baseline-v3` = 38229f5, `baseline-v2` = bc952a8, `baseline-original` = original main.py.
**In flight:** none. All worktrees removed. The user is compacting the conversation before the next task.
**Open:** D1-D7 and multi-server Q1-Q12 need the user's answers before the build (tasks/triage.md, "Status after wave 1"); D8 needs the language list (wave 3). Q3 fact is known (decisions.md).
**Next:** go through D1-D7 and Q1-Q12 with the user (recommendations in tasks/triage.md and tasks/proposals/multi-server.md section 6); record answers in decisions.md; re-read proposal section 3.6 against task 24's exclusion work; write contract v2 into plan.md (tasks M1, M2a-c, M3) and get the user's explicit yes; then /dispatch the build.
**Read first:** tasks/triage.md, tasks/proposals/multi-server.md, tasks/bugs/INDEX.md, decisions.md (2026-12-15 lines), plan.md tasks 18-25, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking. Wave fixes: hunt tests lose their @finding marker in place; new tests go in tests/regress/.
