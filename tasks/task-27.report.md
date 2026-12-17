# Task 27 report: M2a per-server pipeline
Findings (all fixed):
- BH-BT-8, BH-ST-15: one global revision. core.py `revision_for` returns (global, the server's own count) and `bump_revision(gid)` bumps only that server. Tests: hunt BT `test_glossary_change_in_one_server_does_not_reopen_reactions_in_another`, hunt ST `test_a_glossary_change_in_one_server_does_not_empty_the_cache_of_every_server`, test_pipeline.
- BH-BT-3: one global log channel. `notify_log_channel(text, guild_id=None)`: a server's alert uses its own LOG_CHANNEL_ID override when that channel is in that server, otherwise the global channel. API-key alerts use the global channel only. `_fail_all` routes flush failures to the channel's server and call failures to the pack's server; `_alert_post_failure` routes to the channel's server. Test: tests/regress/test_bt_3_log_channel_per_server.py.
- BH-BT-4 (A2): `_dedicated_channel(guild_id, channel_id)` is resolved separately for each entry's server. A channel that is missing, unreachable or in another server makes that server's entries post in their source channel. That server's log channel then gets the new alert, at most once per 10 minutes per server (key `("translations channel", gid)`). `_output_channel` no longer returns None. Tests: hunt BT `test_missing_dedicated_channel_still_posts_in_the_source_channel` (now set as guild 111's override), test_pipeline.
- BH-BT-13 / D3: ignored users are now refused on the reaction path and in the menu ("❌ I don't translate messages from this user."). Auto and edit already refused them. Tests: hunt BT `test_reaction_skips_ignored_users`, test_pipeline `test_ignored_users_are_never_translated`.
- BH-BT-9 / D4: reactions inside the cooldown are ignored. The menu replies "⏱️ Please wait {ceil, at least 1}s before using this command again." Edits are held in `bot._held_edits` until the cooldown ends; a later edit replaces the held text, and deleting the message drops it. Test: tests/regress/test_bt_9_on_demand_cooldown.py.
- 3.3 and 3.8 and A1 (BH-CM-16 no longer applies): server-scope keys now resolve to the server's override, else the built-in default (`GuildConfigStore.settings_for`). The one-time migration runs in `on_ready` (`_migrate_env`, `_migrate_watched_channels`, `GuildConfigStore.migrate_env`). It also turns off channel overrides that were on but not watched, so the effective state is kept (assumption). `_channel_is_watched` and the menu's not-watched reply are removed. Startup now logs once that WATCHED_CHANNEL_IDS is ignored, and the startup line no longer shows an output mode.
Approach: the fallback rule in the store switched; core takes one snapshot per operation as task 26 left it. Server checks run where the channel is used. The `.env` read for server keys stays in stores/guild_config.py (static ban).
Checks: check PASS (986 passed, 44 xfailed). pyflakes clean. The new tests fail on the base code (checked by swapping in the base files). check-seams has one failure: module_map still lists `_channel_is_watched`, which main drops at merge.
Tests changed (in Owns):
- pin BT test_core: dedicated tests use overrides; `..._missing_posts_nothing_and_alerts` renamed to `..._posts_in_the_source_channel_and_alerts` (A2); on_ready line; bump_revision per server; two tests clear `on_demand_cooldowns` (D4).
- pin TX test_pin_text: `test_channel_is_watched` removed (A1).
Approved out-of-Owns edits (main, 2026-12-17):
- pin CM test_translate: `test_menu_in_unwatched_channel` deleted.
- probes_pin_tx: `_channel_watch` probe and its map entry removed.
- test_menu `test_glossary_add_remove_list` and test_glossary_moderation add/remove-bumps tests: assert `revision_for(111)`.
- test_settings: `test_bot_accessors_and_new_state` (per-server bump) and the personality test (user 201 reacts in guild 222).
- regress test_bt_2: `dedicated` fixture uses overrides; unused cfg import dropped.
- pin BT test_post_failure_alerts `test_missing_dedicated_channel_alerts_once`: override, new alert text, two reactors.
Additions: `TranslateBot._guild_revisions`, `_held_edits`, `_server_log_channel`, `_migrate_env`, `_migrate_watched_channels`, `_edit_language`, `_release_held_edit`; `GuildConfigStore.migrate_env`. No store shape, command or prompt change, so no approval rows.
Scope (check-scope --label task-27: 5 CHANGED, all inside Owns or caused there):
- core `_output_channel[bt]`: A2. The server check moved to `_dedicated_channel`, so the probe's cross-server pass-in now returns that channel.
- core `_post_translations[multi]/missing,reachable`: 3.3. The probe sets `cfg.OUTPUT_MODE`, which servers no longer inherit.
- glossary `register[pin-cm]` 'revision' 2 -> 0: 3.4, from core `bump_revision` (glossary.py unchanged).
- translate `register[multi]/menu`: D4. The probe's user reacted just before using the menu.
Open, for other tasks:
- translate.py's config import block gains IGNORED_USER_IDS, ON_DEMAND_COOLDOWN and `import math`; task 29 adds imports there too.
- Hunt BT `test_dedicated_channel_of_another_server_leaves_this_server_in_its_source_channel` (not mine) still sets cfg; it passes but no longer tests anything (test_pipeline covers the case).
- Hunt BT-6 is unchanged: it still xfails.
