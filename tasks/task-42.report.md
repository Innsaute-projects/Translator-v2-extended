# Task 42 report: stores and cleanup

Approach: each store got small forget/clear methods; one new module, `bot/forget.py`, registers listeners with `bot.add_listener`; the rest are direct fixes at their cause.

## Per finding
- **ST-14 fixed.** `TranslationCache.put` returns without storing an entry larger than `max_chars` (after dropping a stale entry under the same key). Test: hunt `test_an_entry_too_big_for_the_cache_does_not_flush_the_others` (marker removed).
- **ST-16 fixed.** `MuteStore.unmute` goes through `is_muted`, so an already-expired mute answers False. Hunt test (marker removed).
- **CM-11 fixed.** `moderation._field_value` shows whole lines under about 980 characters, then "…and N more" (N = lines left out). Hunt test (marker removed).
- **ST-18 fixed (W3-4, W3-5).** New: `known_guilds()` and `forget_guild()` on GuildAuthStore (`revoke` now returns bool), AutoTranslateStore, MuteStore, GlossaryStore, StatsStore, GuildConfigStore; `AutoTranslateStore.forget_channel` (override and exclusion); `GuildConfigStore.forget_channel` (clears an own TRANSLATIONS_CHANNEL_ID / LOG_CHANNEL_ID that names the channel); `MuteStore.drop_expired`. `bot/forget.py` listeners: guild remove (everything, auth included), `on_guild_channel_delete`, `on_raw_thread_delete`, and the first `on_ready` (servers no longer in `bot.guilds`, expired mutes). Test: `tests/regress/test_st_18_forget_unusable_state.py`.
- **CM-14 fixed (W3-8).** `/autotranslate channel` gets the choice "follow server" (value `follow`) -> `AutoTranslateStore.clear_channel`. Replies: "✅ <#id> now follows the server setting (**ON/OFF**)." or "ℹ️ <#id> has no setting of its own; it already follows the server." Option text of `enabled` reworded. Test: `tests/regress/test_cm_14_follow_server.py`. Approval row: `tasks/approved-changes/task-42.tsv` (command autotranslate, W3-4..W3-10 plan line).

## Tests changed
- `tests/pin/ST/test_pin_cache.py::test_char_limit_evicts_oldest_and_an_oversize_entry_is_not_stored` (renamed): an oversize entry is no longer stored and no longer flushes the cache (ST-14).
- `tests/pin/CM/test_glossary_moderation.py` two `test_autotranslate_list_truncates_*`: now expect whole lines and "…and N more" instead of a mid-line cut and "…and 62 total" (CM-11).
- Hunt CM-11 test: its line check also accepts the fixture's timed mute (`...:R>)`), which the original `endswith("(indefinitely)")` wrongly rejected.

## Checks
`check` PASS (1282 passed, 13 xfailed); `check-seams` PASS; `check-scope --label task-42`: 4 areas (cache.put, MuteStore.unmute, moderation register, /autotranslate command), all in Owns and explained above. New store methods and forget.py are additions, not behaviour areas.

## Assumptions and open issues
- Assumption: the startup purge is skipped for servers when `bot.guilds` is empty (more likely a connection problem than a bot in no servers; a wrong purge cannot be undone). Mute expiry still runs. It runs once per process.
- Threads of a deleted channel/forum keep their auto-translate entry (stores hold no parent id; Discord sends no per-thread event for them). Deleting a thread itself is handled.
- New top-level names for the module map: `translatebot.bot.forget` (`register`, `forget_guild`, `forget_channel`, `forget_stale`).
- `GuildAuthStore.revoke` now returns bool (was None); core's `on_guild_remove` call is unaffected. Core's on_guild_remove stays; both run, `revoke` is idempotent.
- Offline tests call the registered listeners via `bot.extra_events` because the unconnected bot has no event loop to `dispatch` through.

## Verify round 1 (all three fixed)
1. "follow server" reply names what is followed: thread with a parent that has its own setting -> "✅ <#thread> now follows <#parent> (**ON/OFF**)."; else "now follows the server setting (**value**)" (the value is `is_enabled`, parent included). The "no setting of its own" note now also names it. Test: `test_a_thread_says_what_it_follows` (test_cm_14); the existing no-override test text updated.
2. Startup purge has a 7-day grace: new `MissingGuildStore` (stores/guild.py, `data/missing_guilds.json`, `bot.missing_guilds`) records the time a server with data is first missing; `forget_stale(bot, now)` deletes only after `FORGET_AFTER_SECONDS` (7 days, in bot/forget.py), unmarks servers that are back or gone. `on_guild_remove` still deletes at once and unmarks. Empty-guilds skip kept (expired mutes still dropped). Tests in test_st_18: marks-then-deletes after a week, reappearing unmarks, real leave immediate.
3. `GuildConfigStore.forget_channel` also clears the server's own OUTPUT_MODE when the deleted channel was its TRANSLATIONS_CHANNEL_ID (falls back to same_channel). Test: `test_a_deleted_translations_channel_also_ends_dedicated_mode`. No bump_revision: these settings do not shape translations (`invalidates_cache` is false for both).
Module map: added `translatebot.bot.forget` (FORGET_AFTER_SECONDS, forget_guild, forget_channel, forget_stale, register) and `MissingGuildStore` in stores.guild. Re-check: check PASS (1287 passed), seams PASS.
