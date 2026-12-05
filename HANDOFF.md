# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batches 1, 2, 2b and task 17 merged (8ce2f98): check 728 PASS, seams 24 PASS. `baseline` = bc952a8 (pre-menu cleaned code); `baseline-original` = original main.py.
Batch 3 (tasks 10–14: hunts TX/ST/BT/CM + multi-server spike) launched from the base logged in tasks/log.tsv; hunters run check-scope with `--base <that base>`.
**In flight:** none. Batch 3 PAUSED at usage limit. 11 (ST hunt, 18 findings) is FINISHED (not merged). 14 (spike) written but stopped: on resume it checks the design against 512 MB / 1 GB (cache default 20M chars, config.py:50). 10, 12, 13, 14 stopped: resume with `Task N. Resume in worktree <path>`.
**Open:**
- Hosting limit: 512 MB RAM, 1 GB disk (user). Language-detection question answered (scratch benchmark: lingua 0 missed/8 false+, langdetect 2/10, py3langid 10/0 on 70 synthetic chat lines); no decision yet.
- Hunt inputs: tasks/proposals/cleanup-*.md (suspected-bug entries), tasks/findings/split-notes-*.md.
**Next:** verify hunts (they write only tests/findings), merge 10→14, then STOP for the user: reconcile spike with `Multi-server: yes` findings, triage for /wave.
**Read first:** plan.md (Tasks 10–14, Batches), decisions.md, tasks/log.tsv, tasks/verify-patterns.md.
**Notes:** never start the bot (.env has a live token). Merged worktrees may be removed without asking (decisions.md).
