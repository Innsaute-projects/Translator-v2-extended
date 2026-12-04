# Task 9 progress (cleanup CM: commands/*, app.py)
## Plan
1. Pin tests tests/pin/CM/ (builders 9.1-9.5, one file each) + probes tests/diff/probes_pin_cm.py; commit "task 9: pin".
2. Behaviour-preserving cleanup, one kind per commit: (a) fold `_require_guild and _require_admin` into one helper;
   (b) split long functions (translate_range, run_translate, ask_command, config_command) into module-level helpers;
   (c) flatten _readable_channel nesting; (d) docstrings/comments.
3. Proposals tasks/proposals/cleanup-CM.md (no unused code: find-unused only flags app.main, used by main.py);
   suspected bugs listed; log one `question`.
## Done
- read plan/contracts/decisions, all CM code; setup ok; find-unused: nothing in CM.
- builders 9.1-9.5 spawned (answers: /tmp/claude-1000/s/324846245826/scratchpad/ticket-9.N.txt; files tests/pin/CM/test_{helpers,admin_apikey,ask,glossary_moderation,translate}.py)
- probes tests/diff/probes_pin_cm.py + sanity test tests/pin/CM/test_probes_cm.py: PASS; check-scope 78 areas UNCHANGED
- proposals draft tasks/proposals/cleanup-CM.md (CL-CM-1..4, all suspected-bug)
- logged note: fake gaps (FakeThread.get_member missing; command() can't take option "name")
## Next
- wait for builders; review their files; full check; commit "task 9: pin CM behaviour"
- then cleanup commits (see plan); don't touch translatebot/ until pins are committed
## Open questions
## Last check
