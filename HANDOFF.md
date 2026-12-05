# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batches 1, 2, 2b and task 17 merged (8ce2f98): check 728 PASS, seams 24 PASS. `baseline` = bc952a8 (pre-menu cleaned code); `baseline-original` = original main.py.
Batch 3 (tasks 10–14: hunts TX/ST/BT/CM + multi-server spike) launched from the base logged in tasks/log.tsv; hunters run check-scope with `--base <that base>`.
**In flight:** 10, 12, 13, 14 RESUMED (same agents). 11 FINISHED (not merged). Stopped with WIP committed + progress files: 10 (TX), 12 (BT: 20 findings, BT.md unwritten), 13 (CM: 17 findings, CM.md + probe self-test unwritten), 14 (spike written; hosting-limit check left). Resume: `Task N. Resume in worktree <path>`.
**Open:**
- Hosting limit: 512 MB RAM, 1 GB disk (user). Language-detection question answered (scratch benchmark: lingua 0 missed/8 false+, langdetect 2/10, py3langid 10/0 on 70 synthetic chat lines); no decision yet.
- Hunt inputs: tasks/proposals/cleanup-*.md (suspected-bug entries), tasks/findings/split-notes-*.md.
**Next:** verify hunts (they write only tests/findings), merge 10→14, then STOP for the user: reconcile spike with `Multi-server: yes` findings, triage for /wave.
**Read first:** plan.md (Tasks 10–14, Batches), decisions.md, tasks/log.tsv, tasks/verify-patterns.md.
**Notes:** never start the bot (.env has a live token). Merged worktrees may be removed without asking (decisions.md).
