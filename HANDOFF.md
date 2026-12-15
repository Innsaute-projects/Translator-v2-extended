# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Wave 1 steps 1 (tasks 18-23) and 2 (task 24) merged: check 937 PASS + 48 xfail, seams PASS, snapshots refreshed. Step 3 (task 25) running from base d4a6849. `baseline` = 38229f5; `baseline-v2` = bc952a8.
**In flight:** task-owner for task 25 (worktree path in its `launched` line in tasks/log.tsv). All merged worktrees removed.
**Open:** D1-D8 and multi-server Q1-Q12 stay open until after wave 1 (user). Step-1 and task-24 design choices were passed to the user (no objection so far).
**Next:** verify task 25 (sonnet; base d4a6849); merge; check, seams, scope; then show the wave-1 scope and ask an explicit yes to move `baseline` (old -> baseline-v3); wave-1 report; then D1-D8 / Q1-Q12 with the user before the multi-server build.
**Read first:** plan.md tasks 18-25, tasks/bugs/INDEX.md, tasks/wave-brief.md, decisions.md (2026-12-15 lines), ~/.claude/skills/wave/SKILL.md, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking.
