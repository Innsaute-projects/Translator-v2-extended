# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batch 1 (tasks 1, 2, 3, 4) running from base `2128c64`.
**In flight:** task 1 builder, task 2 builder, task 3 task-owner (sonnet), task 4 task-owner (opus); all in .claude/worktrees/ (paths in their `launched` log lines).
**Open:** none.
**Next:** verify task 4 when it logs built; merge 1→2→3→4; run all checks; then STOP and report to the user. Batch 2 starts only on the user's go-ahead.
**Batch-2 reminders:** config.py ownership passes to task 6; collect every CL proposal for the user in one message (silence approves none); ask to move `baseline` after the batch-2 merge.
**Read first:** plan.md, decisions.md, CLAUDE.md, tasks/log.tsv, tasks/findings/split-notes-kickoff.md.
**Notes:** host RAM is tight (2.3 GB free of 15.5); checks queue on /tmp/translator-check.lock. Never start the bot (.env has a live token).
