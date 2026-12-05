# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batch 2 (tasks 5–9) merged at e2c28b0: check 687 PASS, seams 24 PASS, scope batch-2 CHANGED 4 (all approved: TX-3 ×2, ST-4, ST-5).
Task 17 (orchestrator: CL-TX-2 + CL-BT-9) done at bc952a8.
**In flight:** batch 2b (tasks 15 opus, 16 sonnet), base 5a51a4d. Batch-2 worktrees removed.
**Open:**
- REMIND USER at the end of the build: update the verifier agent definition (~/.claude/agents/verifier.md) so it reports doubtful behaviour even when the plan specifies it (task 16: it saw "owner prompt = everyone's default" and stayed silent).
- baseline moved to bc952a8 (original = baseline-original).
- Bugs for hunts: tasks/proposals/cleanup-*.md (suspected-bug entries) + tasks/findings/split-notes-*.md.
**Next:** wait for 15/16 built; verify both on opus (commands, permissions, data shape); merge 15→16.
**Read first:** plan.md (Tasks 15–16, Batches), decisions.md (lines 20–28), tasks/log.tsv.
**Notes:** never start the bot (.env has a live token). Host RAM ~2.8 GB free.
