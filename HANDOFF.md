# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`, batch 1 merged at 219bf7e. Batch 2 NOT started: paused for the user's go-ahead (decisions.md).
**In flight:** nothing. Batch-1 worktrees still exist under .claude/worktrees/ (agent-a410…, a1aa…, a377…, a216…); remove once the user agrees.
**Open:**
- Waiting on the user: look at the merged code, then go-ahead for batch 2 (tasks 5, 6, 7, 8, 9).
- Bugs noted for later hunts (tasks/findings/split-notes-kickoff.md): private-thread get_member crash (CM); close() leaves batches undrained (BT); Indonesian→tl (TX); 39-char stats label (ST); _text unused (TX).
**Next:** on go-ahead: snapshot commit, then launch task 5 (builder) and tasks 6–9 (owners; 8 and 9 on opus). config.py ownership passes to task 6.
**Batch-2 reminders:** collect every CL proposal for the user in one message (silence approves none); ask to move `baseline` after the merge.
**Read first:** plan.md, decisions.md, CLAUDE.md, tasks/log.tsv, tasks/findings/split-notes-*.md, tests/fakes/README.md.
**Notes:** never start the bot (.env has a live token). Host RAM is tight (~2 GB free).
