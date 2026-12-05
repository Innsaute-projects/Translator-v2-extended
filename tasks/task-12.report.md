# Task 12 report: bug hunt BT (bot/*, api/client.py)

## Approach
I read every function in `bot/{batching,embeds,core}.py` and `api/client.py` and started from CL-BT-1, 2, 3, 6, 7 and 8 and the kickoff note on `close()`.
Each finding I could reproduce offline got an xfail(strict) test on the fakes (`flow_bot`, `fake_model`). With `--runxfail`, each of these tests fails at its last assertion, the one that shows the bug. Findings that cannot be tested offline have exact steps instead.
discord.py 2.7.1 behaviour was checked in its source (the message cache in state.py, `Client.run`).

## What was built
- `tasks/findings/BT.md`: 20 findings, most severe first. 13 are confirmed by tests and 7 are likely. It also has "Seen in other areas" (2, CM) and "Fake gaps" (2).
  - security: BH-BT-1 /ask failure reply shows the API host (CL-BT-3); 2 dedicated mode copies private-channel content; 3 one global log channel for all servers.
  - wrong-result: 4 missing dedicated channel silences every server (CL-BT-1); 5 embeds over 6000 characters are never posted (CL-BT-2); 6 a stale queued edit is posted; 7 api_calls counts calls that never went out (CL-BT-7); 8 one global revision across servers.
  - abuse: 9 no per-user limit on reactions or edits.
  - ux: 10 a flush failure fails requests already queued (CL-BT-6); 11 a reaction whose post failed counts as done; 12 a reaction on an auto-translated message reposts it; 13 reactions ignore IGNORED_USER_IDS (CL-BT-8); 14 a delete during the send leaves the post; 15 the post list is in memory only; 16 edits of messages outside discord.py's cache are missed; 17 `_take_packed` sends messages out of order; 18 shutdown drops work silently.
  - perf: 19 re-queueing an edited message skips the language checks; 20 a new HTTP session per request.
  - Multi-server: yes for BH-BT-3, 4, 8, 15 and 16.
- `tests/hunt/BT/test_hunt_core.py`: 12 xfail tests and 3 pins. `test_hunt_client.py`: 1 xfail test and 1 pin. `test_probes_bt.py`: checks that each probe runs.
- `tests/diff/probes_bt.py`: probes for embed total length, `_output_channel` per server and `_take_packed` order (areas suffixed `[bt]`).

## Checks
- `scripts/check.sh tests/hunt/BT`: PASS (7 passed, 13 xfailed). It also passed 3 times in a row before the probes were added, so no sign of flakiness.
- `scripts/check.sh` (full): PASS (735 passed, 1 skipped, 13 xfailed).
- No existing tests were changed. Note for the wave: fixing BH-BT-12 means changing the pin `tests/pin/BT/test_core.py::test_reaction_uses_cache_after_auto_translation`.

## Scope
`scripts/check-scope.sh --label task-12 --base 7d31947`: UNCHANGED (133 areas). No file under `translatebot/` was touched.

## Assumptions
- BH-BT-13: I assumed IGNORED_USER_IDS means "never translate these users". The user should confirm this before it is fixed.
- BH-BT-9 (rate limits) has no test, because the right limit is the user's choice.

## Open issues
- Fake gap: `FakeDiscord.edit` passes the same object as `after`, but discord.py passes a fresh Message. BH-BT-6 still holds either way.
