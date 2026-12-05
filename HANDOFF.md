# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batch 2 (tasks 5–9) merged at e2c28b0: check 687 PASS, seams 24 PASS, scope batch-2 CHANGED 4 (all approved: TX-3 ×2, ST-4, ST-5).
Task 17 (orchestrator: CL-TX-2 + CL-BT-9 constants into config.py) committed bc952a8; verifier running (sonnet).
**In flight:** task-17 verifier. Batch-2 worktrees (6 ab9ce…, 7 a6d89…, 8 a8f06…, 9 a26ae…) still exist; remove once the user agrees.
**Open:**
- Ask the user: move `baseline` tag to the cleaned code (explicit yes needed); remove batch-2 worktrees.
- Bugs for hunts: tasks/proposals/cleanup-*.md (suspected-bug entries) + tasks/findings/split-notes-*.md.
**Next:** task 17 verify → done; then batch 2b: snapshot commit, launch task 15 (owner, opus) and 16 (owner, sonnet) per plan.md "Tasks 15–16".
**Read first:** plan.md (Tasks 15–16, Batches), decisions.md (lines 20–28), tasks/log.tsv.
**Notes:** never start the bot (.env has a live token). Host RAM ~2.8 GB free.
