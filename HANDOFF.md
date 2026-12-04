# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`, batch 2 base 6d87539. Task 5 done (27685cb). Tasks 6–9: preserving work built + verified NO CONCERNS; not merged.
**In flight:** none running. Worktrees (owners resumable by SendMessage): 6 agent-ab9ce1bab6dc157fb, 7 agent-a6d89b3be7a340334, 8 agent-a8f0623e5eb0f6a35, 9 agent-a26aeac10a5dbda7d.
**Open:**
- Waiting on the user: answers to 27 proposals (tasks/proposals/cleanup-{TX,ST,BT,CM}.md in each worktree). Recommended: approve TX-1,2,3, BT-9, ST-4,5, BT-5 (10 min); defer BT-4, TX-7; reject ST-3 optional tidy; suspected bugs → hunts. Silence approves none.
- If approved, TX-2 + BT-9 (module-map moves, cross-area) are applied by the orchestrator after the merge.
- Merge items: add task 6 names (_SECONDS_PER_UNIT, _entries_by_id) and task 9's 12 helpers (task-9.report.md) to module_map.json. Task 9 contains cherry-pick of 9babb77 (fakes).
**Next:** relay answers to owners → they apply approved CLs (one commit each) → re-verify → merge 6→9 → ask user to move `baseline`.
**Read first:** plan.md (Tasks 6–9, Cleanup proposals), decisions.md, tasks/log.tsv, task-{6..9}.verify.txt.
**Notes:** never start the bot (.env has a live token). Host RAM ~2.8 GB free.
