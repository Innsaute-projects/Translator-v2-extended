# Task 10 report (TX bug hunt)

Approach: read every function in config.py, text.py, prompts.py and api/parsing.py, plus their consumers (api/client.py, bot/core.py, commands/admin|moderation|translate|helpers). Probed suspicious inputs, then wrote one test per confirmed bug. No file under translatebot/ was changed.

Built:
- `tasks/findings/TX.md`: 20 findings (BH-TX-1 to 20), most severe first, with the deferred cleanup entries mapped (CL-TX-4 = BH-TX-2, CL-TX-5 = BH-TX-3, CL-TX-6 = BH-TX-7, CL-TX-7 = BH-TX-5, CL-TX-8 = BH-TX-14), "Seen in other areas" and "Fake gaps".
- `tests/hunt/TX/test_hunt_{config,parsing,text}.py` and `test_probes_run.py`: 37 xfail(strict) tests marked `finding(...)` for 18 findings, plus passing tests that pin correct behaviour next to each (nan in the 0..1 parser, `_retry_after("nan")`, unparseable reply fails, duration units, link forms, ...).
- `tests/diff/probes_tx.py`: four probe areas ending `[tx]` on the inputs behind the findings.

Highlights: BH-TX-1 (security: `load_dotenv` expands `${VAR}`, so `/config` can make a later start load the bot token as a setting that admins can view), BH-TX-2 (nan/inf in numeric settings), BH-TX-3 (Retry-After inf), BH-TX-4 (mute "0m" and huge durations), BH-TX-5 (bad ID in .env crashes at import).

Checks: `scripts/check.sh tests/hunt/TX` PASS (30 passed, 37 xfailed). Full `scripts/check.sh` PASS (758 passed, 1 skipped, 37 xfailed). `scripts/check-scope.sh --label task-10 --base 7d31947`: UNCHANGED.
Old tests updated: none. approved-changes: none needed (no behaviour change).

Assumptions: BH-TX-15 (language option into the system prompt) and BH-TX-20 (global settings) have no marked test: one needs a real model, the other is design (task 14). BH-TX-14 is likely a won't-fix, but its xfail test stays so a future fix is noticed. Dropped after checking: fit_to_budget overhead (+40 chars only when one item exceeds the budget) and a `/config` backslash corruption of .env (python-dotenv escapes it).

Open issues for other tasks: the Seen-in-other-areas list in TX.md (config_command permission scope, client retry-after cap, glossary limits, stats label keys, mute "0m" reply). BH-TX-6 quadratic-time claim is measured by hand (about 10 s for 40,000 unclosed brackets), not tested.
