# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure` on top of `main` (= tag `baseline`, the original main.py). No batch running.
**In flight:** nothing. No agents, no parked jobs.
**Open:**
- plan.md (now with a cleanup phase, tasks 6-9) awaits user approval; the user is reading it.
- The plan review (Opus) has been addressed in full; see decisions.md 2026-12-04.
**Next:** on approval, `/dispatch` batch 1 (tasks 1, 2, 3, 4 in parallel). Merge 1→2→3→4; after each: check, check-seams, check-verbatim, check-scope.
**Batch-2 reminders:** config.py ownership passes to task 6; collect every CL proposal and put them to the user in one message (silence approves none); ask to move `baseline` after the merge.
**Read first:** plan.md, decisions.md, tests/seams/module_map.json, CLAUDE.md, tasks/findings/split-notes-kickoff.md.
**Notes:** state files live in data/ (git-ignored); .env stays at the root with a live token: never start the bot.
