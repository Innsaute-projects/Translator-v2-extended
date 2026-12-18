# Task 39 report: dead-code cleanup of translatebot/

Approach: phase 1 wrote tasks/proposals/cleanup-2.md (CL-DC-1..10, plus CL-DC-11 added at your request); phase 2 merged `restructure`
(task 40) and applied each approved item as its own commit; CL-DC-4 is the last commit so it can be dropped.

Built (one commit per item, in this order):
- CL-DC-1 `MAX_LANGUAGE_LABEL`, CL-DC-2 `SETTING_SCOPES`, CL-DC-3 `display_setting` deleted (module_map names removed).
- CL-DC-5 `_preceding_messages` folded into `gather_context`; CL-DC-6 `_edit_language` -> `_foreign_language`, also used by `on_message`;
  CL-DC-7 direct return in `_translate_text_or_message`.
- CL-DC-8 plan-code tags (D1..D4, A4, MS-1, W8, W3, W3-D3, "contract v2") removed from comments, wrong "single-file order" comment fixed,
  `detect_foreign_language` docstring re-wrapped. CL-DC-9 16 one-line docstrings; usage.py `_positive_or_zero`/`_positive` ->
  `_non_negative`/`_at_least_one`. CL-DC-10 ask.py constants moved above `register`.
- CL-DC-11 `/stats` is now `commands/stats.py` (`register(bot)`, called right after glossary in `register_commands`).
- CL-DC-4 the one-time .env migration is gone: `_migrate_env` and its helpers, `_migrated()` gates, `WATCHED_CHANNEL_IDS`,
  `MIGRATION_RETRY_DELAYS`, `migrated_env`/`migrate_env`/`env_translations_channel`. guild_config.json is now `{"guilds": ...}`; an old file
  with `migrated_env` loads fine and drops the key at the next save.

Checks (final): `check` PASS (1262 passed, 1 skipped, 16 xfailed); `check-seams` PASS; `check-scope --label task-39 --base 0baa23f`
UNCHANGED (170 areas); pyflakes clean; find-unused lists only the `main` false positive.

Tests changed: CL-DC-1 one assertion; CL-DC-3 two pin tests now call `display_value(getattr(cfg, key))` (kept, not deleted) and the probe in
tests/diff/probes_pin_tx.py (row and its key renamed to `...display_value[pin]`); CL-DC-4 deleted the migration section of
tests/multi/test_pipeline.py, the migration test in test_isolation.py and `test_nothing_is_watched_any_more` (WATCHED_CHANNEL_IDS is gone);
test_settings.py, test_pin_config.py, test_translate.py (menu-in-thread test renamed, no longer sets WATCHED), test_tx_5 (uses
IGNORED_USER_IDS for the id-list case), conftest env key list updated. Snapshot: one approval row in tasks/approved-changes/task-39.tsv
(store guild_config.json, no `migrated_env`); the orchestrator's update-snapshots.sh will fold it into contract.json.

Scope (check-scope UNCHANGED, as the migration needs a first start with an unmigrated file, which no probe does): all areas are inside
translatebot/ plus the tests named above.

Assumptions: CL-DC-4 rests on your (orchestrator's) confirmation that the host's guild_config.json has `"migrated_env": true`; if it does
not, drop commit df3da38 (it is last). A `.env` that still has WATCHED_CHANNEL_IDS is now silently ignored (no warning line).

Open: OUTPUT_MODE and TRANSLATIONS_CHANNEL_ID (server scope) are still read from .env into `cfg` though nothing uses those values now;
for a later settings cleanup. plan.md's file table still lists /stats under commands/glossary.py (not mine to edit).
