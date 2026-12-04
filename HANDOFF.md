# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`. Batch 2 running; task 5 done (27685cb). Base for tasks 6–9 = the commit that adds this HANDOFF (see log note).
**In flight:** tasks 6 (TX, sonnet), 7 (ST, sonnet), 8 (BT, opus), 9 (CM, opus), task-owners in worktrees (paths in their `launched` log lines).
**Open:**
- Collect every CL proposal from 6–9 and put them to the user in ONE message; silence approves none.
- Batch-1 worktrees still under .claude/worktrees/ (agent-a410…, a1aa…, a377…, a216…); remove once the user agrees.
- Bugs noted for hunts (tasks/findings/split-notes-kickoff.md): private-thread get_member crash (CM); close() leaves batches undrained (BT); Indonesian→tl (TX); 39-char stats label (ST); _text unused (TX).
**Next:** wait for `built`/`question` lines; verify each (sonnet for 6/7, opus for 8/9); relay proposals; merge 6→9; ask to move `baseline`.
**Read first:** plan.md (Tasks 6–9, Cleanup proposals), decisions.md, tasks/log.tsv, tasks/findings/split-notes-*.md, tests/fakes/README.md.
**Notes:** never start the bot (.env has a live token). Host RAM ~2.8 GB free.
