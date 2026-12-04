# Task 4 progress

## Plan
- fakes (discord_fakes.py, interactions.py, world.py), model server (model.py), fixtures, README, tests/flow.

## Done
- all built; tests/flow: 19 tests (test_fakes.py 8, test_flows.py 11) PASS twice; full check PASS;
  check-scope task-4 UNCHANGED; pyflakes clean on tests/fakes tests/flow.

## Next
- commit, report, log built.

## Open questions
- none. Seen bot bug (for CM hunt): commands.helpers._readable_channel calls channel.get_member on a private
  thread; real discord.Thread has no get_member -> AttributeError for non-manage_threads users.

## Last check
- scripts/check.sh: PASS (25 passed, 1 skipped); tests/flow PASS x2 (19 passed)
