# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batches 1, 2, 2b, 3 merged: check 793 PASS + 88 xfailed (findings), seams 24 PASS. `baseline` = 38229f5 (moved 2026-12-15, scope UNCHANGED); `baseline-v2` = bc952a8 (pre-menu); `baseline-original` = original main.py.
**In flight:** none. All worktrees removed.
**Open:** STOPPED for the user. Wave 1 is planned in tasks/triage.md ("Wave 1 detail": groups 1A-1H). W1-W3, W5-W8 decided (decisions.md 2026-12-15). W4 was redesigned by the user (channel exclusion, task 1G); its details and the contract changes it needs are asked. D1-D8 (incl. multi-server Q1-Q12 and the Q3 WATCHED_CHANNEL_IDS fact) are needed before the multi-server build, not before wave 1.
**Next:** record answers in decisions.md; /wave wave 1: tasks/bugs/INDEX.md, tasks/wave-brief.md, plan.md tasks 18+ (1A-1F in parallel, then 1G, then 1H); then the multi-server build (M1 -> M2a-c -> M3) as contract v2; then waves 2-3.
**Read first:** tasks/triage.md, tasks/findings/*.md, tasks/proposals/multi-server.md, decisions.md, tasks/verify-patterns.md, ~/.claude/skills/wave/SKILL.md, ~/.claude/skills/dispatch/run-loop.md.
**Notes:** never start the bot (.env has a live token). Hosting: 512 MB RAM, 1 GB disk. Merged worktrees may be removed without asking.
