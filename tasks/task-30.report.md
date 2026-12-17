# Task 30 report: /ask quota per user (D1, BH-ST-11)

**BH-ST-11: fixed.** Cause: `use_daily_quota(limit)` had one bot-wide counter. Now `AskConfigStore.usage_counts{user:int}` (reset when `usage_day` changes) and `daily_limits{user:int}`.
Proof: `tests/hunt/ST/test_hunt_st.py::test_one_user_cannot_use_up_the_daily_quota_of_everyone_else` (finding decorator removed, now calls `use_daily_quota(user, default)`) and `tests/regress/test_st_11_ask_quota_per_user.py` (per-user, owner counts, `daily_limit` set/reset, removal drops limit).

## Built
- `translatebot/stores/usage.py` (AskConfigStore only): load/dump `usage_counts`, `daily_limits` (old `usage_count` dropped; bad entries skipped, limits must be >= 1); `daily_limit_for(user, default)`; `use_daily_quota(user_id, default_limit) -> bool`; `set_daily_limit(user, n)` (0 removes); `disallow` also drops the limit (and saves when only a limit was left).
- `translatebot/commands/ask.py`: quota reply "📵 You've used all {limit} of your `/ask` calls for today. They reset at midnight UTC."; `/askallow` gets `daily_limit` (Range 0-1000, description as in the contract) with the two reply lines; ignored with `remove:true` (removal drops the limit). Owner counts like everyone. New module constant `ASK_DAILY_LIMIT_MAX = 1000`.
- `fixtures/data/ask_config.json`: `usage_counts {"100": 3}`, `daily_limits {}` (the old count of 3 is now the owner's).
- `tasks/approved-changes/task-30.tsv`: `command * askallow`, `store * ask_config.json`.

## Tests changed (decision D1 shape; edits in files outside Owns approved by main)
tests/pin/ST/test_pin_usage.py (ask store tests), tests/pin/CM/test_ask.py (4 tests: quota text/shape), tests/ask/test_ask_user_prompts.py (old-file load, 2 shape reads), tests/hunt/ST/test_hunt_st.py (the two quota tests beside BH-ST-11's), tests/hunt/CM/test_hunt_ask_admin.py (BH-CM-7 test only: signature/count read), tests/regress/test_st_6_bad_entries.py (ask param list/shape), tests/regress/test_st_8_ask_channel_history_refused.py (count read).

## Checks
`check` PASS (972 passed, 47 xfailed); `check-seams` PASS; `check-scope --label task-30`: 4 areas CHANGED, all ask.py / askallow / AskConfigStore (inside Owns).
Note: `tests/snapshots/contract.json` is not updated (orchestrator, per plan); the approval rows cover it.

## Assumptions / for others
- `/askallow daily_limit` applies in every non-remove branch (also for a user not on the allow-list, e.g. the owner themselves); the reply line is appended and the save note added when changed.
- Quota refusal reports the user's effective limit (own or default).
- Module map: no new top-level name except `ASK_DAILY_LIMIT_MAX` in commands/ask.py (module-private constant).
