# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batches 1, 2, 2b and task 17 merged (8ce2f98): check 728 PASS, seams 24 PASS. `baseline` = bc952a8 (pre-menu cleaned code); `baseline-original` = original main.py.
Batch 3 (tasks 10–14: hunts TX/ST/BT/CM + multi-server spike) launched from the base logged in tasks/log.tsv; hunters run check-scope with `--base <that base>`.
**In flight:** task-owners for 10 (sonnet), 11 (sonnet), 12 (opus), 13 (opus), 14 (opus); worktree paths in their `launched` lines.
**Open:**
- REMIND USER at the end of the build: update ~/.claude/agents/verifier.md so it reports doubtful behaviour even when the plan specifies it (task 16). Project-level line already in tasks/verify-patterns.md.
- Hunt inputs: tasks/proposals/cleanup-*.md (suspected-bug entries), tasks/findings/split-notes-*.md.
**Next:** verify hunts (they write only tests/findings), merge 10→14, then STOP for the user: reconcile spike with `Multi-server: yes` findings, triage for /wave.
**Read first:** plan.md (Tasks 10–14, Batches), decisions.md, tasks/log.tsv, tasks/verify-patterns.md.
**Notes:** never start the bot (.env has a live token). Merged worktrees may be removed without asking (decisions.md).
