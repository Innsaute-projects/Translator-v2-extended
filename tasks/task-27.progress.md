# Task 27 progress (M2a per-server pipeline)

## Done
- Code: guild_config.py (server keys: override else default; migrate_env), core.py (revision per server, log routing,
  A2, migration 3.8 + A1, D3 reaction, D4 reaction + held edits), text.py (_channel_is_watched gone), menu block (D3, D4).
- Tests: hunt BT-4/8/13 + ST-15 unmarked; pin BT/TX updated; approved out-of-Owns edits (main, 2026-12-17);
  new tests/multi/test_pipeline.py, tests/regress/test_bt_3_*, test_bt_9_* (fail on base code, checked).
- check PASS (986 passed, 44 xfailed); seams: only module_map text (_channel_is_watched, main drops it at merge);
  check-scope: 5 CHANGED, all explained.

## Next
- commit, report, log built.

## Open questions
- none
