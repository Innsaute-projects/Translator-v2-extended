# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`; baseline 9c3f130 (wave 2). Task 37 (prompt transcripts) in verify round 3; task 38 (lingua) planned, starts after 37 merges.
**In flight:** task 37 owner, worktree .claude/worktrees/agent-a3db7ada878ae79a4 (fixing verify concern 5: gap counts from the context fetch, one page, cap 50). Verifier for 37 keeps its context (round 3 = last).
**Open:** none waiting on the user. At merge: take main's decisions.md (worktree appended P7/P8 lines); add GAP_COUNT_LIMIT (and other new names) to module_map.
**Next:** when 37 logs built: SendMessage the same verifier "re-check, new head <hash>"; then merge, check, seams, scope, move baseline (ask first: the standing OK was for wave 2 only), then launch task 38.
**Read first:** plan.md tasks 37-38, decisions.md 2026-12-18 lines (P1-P8, W3-D1..D4), tasks/proposals/detection/RESULTS.md.
**Notes:** usage was 95% of the 5-hour limit at 2026-12-18 (reset ~9 min later): no new agents until it resets. Never start the bot. Never bare git stash.
