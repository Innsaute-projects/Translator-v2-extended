# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`, wave 1 step 1 running from base 48961ce. `baseline` = 38229f5 (moved 2026-12-15); `baseline-v2` = bc952a8; `baseline-original` = original main.py.
**In flight:** task-owner agents for tasks 18, 19 (opus), 20, 21, 22, each in its own worktree (paths in their `launched` lines in tasks/log.tsv). Task 23 (CM-4) is done by the orchestrator in the main checkout.
**Open:** none from agents yet. D1-D8 and multi-server Q1-Q12 stay open until after wave 1 (user).
**Next:** verify each task as it logs `built` (verifier, base 48961ce); merge 18-23 in order; then task 24 alone, then task 25; then the baseline move (explicit yes) and the wave-1 report.
**Read first:** plan.md tasks 18-25, tasks/bugs/INDEX.md, tasks/wave-brief.md, decisions.md (2026-12-15 lines), ~/.claude/skills/wave/SKILL.md, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking.
