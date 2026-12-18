# Cleanup proposals: DC (dead code and tidying in translatebot/), task 39

Only translatebot/ was looked at. Sources: `scripts/find-unused.sh` (4 candidates), `vulture --min-confidence 40` (the same 4),
a grep of every function, class, constant and method name for callers in translatebot/, pyflakes (clean), and a read of every
file for duplicates and stale comments. Nothing here changes what the bot does for a user. Entries are cheapest-first;
CL-DC-4 is the one big item and is optional.

Dependencies on task 40: CL-DC-2 touches the `Setting` docstring in config.py and CL-DC-9 touches commands/admin.py; both are
applied only after task 40 is merged (phase 2 starts by merging main).

## CL-DC-1: MAX_LANGUAGE_LABEL is a leftover constant
Kind:       delete-unused
Where:      translatebot/config.py:118 (MAX_LANGUAGE_LABEL = 16)
Evidence:   find-unused: "unused variable 'MAX_LANGUAGE_LABEL'". `grep -rnw MAX_LANGUAGE_LABEL translatebot` gives only the
            definition. It once cut a model's language label to 16 characters; W2-1 replaced that with `normalize_language`
            (one code or "unknown"), so nothing reads it. Outside translatebot/: one assertion in
            tests/pin/TX/test_pin_config.py:258 and the name in tests/seams/module_map.json:33.
Change:     delete the constant; drop `and config.MAX_LANGUAGE_LABEL == 16` from that assertion; remove the name from module_map.json.
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-2: SETTING_SCOPES is only mentioned in a docstring
Kind:       delete-unused
Where:      translatebot/config.py:363 (SETTING_SCOPES) and the `Setting` docstring
Evidence:   find-unused: "unused variable 'SETTING_SCOPES'". The only other hit is the `Setting` docstring ("`scope` is one of
            SETTING_SCOPES"). Nothing validates against it: every scope check compares with a literal ("server", "guild",
            "global"), and the comment above it already explains the three scopes. module_map.json:28 lists the name.
Change:     delete the tuple; keep the comment explaining the scopes; the docstring says "`scope` is "server", "guild" or "global""
            instead; remove the name from module_map.json. (After task 40: it edits `Setting`.)
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-3: display_setting is used only by tests
Kind:       delete-unused
Where:      translatebot/config.py:501 (display_setting)
Evidence:   find-unused: "unused function 'display_setting'". `grep -rnw display_setting translatebot` gives only the
            definition: /config shows values with `display_value(getattr(settings, key))`. Outside translatebot/: two tests in
            tests/pin/TX/test_pin_config.py (test_display_setting, test_display_setting_treats_zero_and_false_as_values),
            tests/diff/probes_pin_tx.py:86 and module_map.json:57.
Change:     delete the function. Delete the two pin tests, which cover only it (`display_value` stays covered through /config
            tests). Change the probe row to `display_value(getattr(cfg, setting.key))` so it still compares old and new.
            Needs your OK to edit tests/diff/probes_pin_tx.py (outside this task's Owns); without it, keep the function.
Risk:       none for the bot; the probe edit is the only test change beyond the two removed tests.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-4: the finished one-time .env migration can go (optional, big)
Kind:       delete-unused (obsolete code; needs your confirmation first)
Where:      translatebot/bot/core.py: `_migrate_env`, `_resolve_for_migration`, `_migration_lookup`, `_watched_channels_plan`,
            `_apply_watched_channels_plan`, `_migrated`, `_migrating`, `_watched_ignored_logged`, `_MIGRATION_RETRY_DELAYS`, the
            migration branch of `on_ready`, and the `_migrated()` checks in `_auto_translate_applies` and
            `_is_force_translate_reaction`; stores/guild_config.py: `migrated_env`, `migrate_env`, `env_translations_channel`;
            config.py: WATCHED_CHANNEL_IDS, MIGRATION_RETRY_DELAYS
Evidence:   about 170 lines that run once, at the first start after the move to per-server settings, and then never again:
            `on_ready` skips the migration once `guild_config.migrated_env` is true, and from then on only logs a warning
            if WATCHED_CHANNEL_IDS is still in .env. They are the hardest code in core.py to read and have no other use.
            Not provable by grep whether it already ran on your live data (never read here): check that
            data/guild_config.json contains `"migrated_env": true`.
Change:     if you confirm it did, delete all of it. `_auto_translate_applies` and `_is_force_translate_reaction` lose the
            `_migrated()` condition (it is always true). GuildConfigStore stops reading and writing `migrated_env` (an old
            file with the key is read without complaint, and the key disappears at the next save). The "WATCHED_CHANNEL_IDS is
            set in .env but ignored" warning goes. A fresh install no longer converts old .env values (it has none). Tests
            that exist only for it (tests/multi/test_pipeline.py migration tests, a few in test_settings.py and
            test_isolation.py), the `migrated_env` setup in tests/conftest.py and its line in tests/snapshots/contract.json
            go or change with it; module_map.json loses the names. Contract snapshot row in tasks/approved-changes/task-39.tsv.
Risk:       if `migrated_env` is not true in your live file, the bot would translate in servers whose old .env settings were
            never carried over. Large test edit (about 35 references), though only tests of the removed code.
Status:     approved (decisions.md 2026-12-18 cleanup lines; applied as the last commit so it can be dropped)

## CL-DC-5: a one-line wrapper around a helper
Kind:       tidy
Where:      translatebot/context.py: `gather_context` and `_preceding_messages`
Evidence:   `_preceding_messages` has exactly one caller, `gather_context`, which only adds `if max_messages <= 0: return []`.
            No test names it (the only grep hit in tests is a test title).
Change:     fold the history fetch into `gather_context` and delete `_preceding_messages`.
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-6: on_message and on_message_edit each carry the same "does it apply, is it foreign" lines
Kind:       tidy
Where:      translatebot/bot/core.py: `on_message`, `_edit_language`
Evidence:   `on_message` does `_auto_translate_applies(message)` then `detect_foreign_language(message.content,
            self.settings_for(message.guild.id))`; `_edit_language` is those same two steps, named after only one of its two uses.
Change:     rename `_edit_language` to `_foreign_language` (docstring: "the language code if the message should be
            auto-translated, else None") and use it in `on_message` too. No test mentions `_edit_language`.
Risk:       none; same calls in the same order.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-7: a variable that is assigned and returned
Kind:       tidy
Where:      translatebot/commands/translate.py:_translate_text_or_message (last two lines)
Evidence:   `result = await bot.api.translate_single(...)` followed by `return result`.
Change:     `return await bot.api.translate_single(...)`.
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-8: comments that point to plan codes nobody can look up
Kind:       tidy (comments only)
Where:      translatebot/config.py:106-115 ("(contract v2, A4)", "(D4)", "(D2)", "(D1)", "(contract v2)", "(MS-1)"),
            stores/base.py:118 ("decision W8"), commands/helpers.py:84 ("decisions.md W3"), stores/guild.py:198 ("decisions.md D2"),
            commands/translate.py:170 and :241 ("(D4)", "(D3)"), stores/guild_config.py:8 ("W3-D3"),
            commands/__init__.py:9 ("original single-file order")
Evidence:   these are task and contract numbers from the build plan. The lines already say what the constant or rule is, so the
            tag adds nothing for a reader without plan.md. The "original single-file order" comment is also wrong: the command
            fingerprint sorts the commands, so registration order no longer matters. The "decisions.md P6/P7/P8" pointers
            are kept: they name a real file and a real line.
Change:     delete the bare code (or rewrite it to a plain reason, e.g. "one server may hold at most this many of the
            RANGE_QUEUE_MAX slots"); fix the order comment to say the groups just register in turn. Also re-wrap the docstring
            of `detect_foreign_language` (text.py), which breaks mid-sentence.
Risk:       none; comments and docstrings only.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-9: helpers with no description, one misleading name
Kind:       tidy
Where:      one-line docstrings for: context.py `_is_own_message`, `_trim_oldest`, `ContextMessage.of`; stores/guild_config.py
            `_default_value`; stores/guild.py `GuildAuthStore.revoke`; stores/usage.py `_positive_or_zero`, `_positive`;
            commands/moderation.py `_on_off`; commands/helpers.py `_require_guild`, `_require_activated`, `_require_admin`,
            `_require_owner`, `_require_ask_access`; bot/core.py `_notify_deleted`, `_flush_after`; commands/admin.py `_refuse`;
            commands/apikey.py `key_name_autocomplete` (admin.py after task 40)
Evidence:   read of every file; these are the only helpers whose purpose is not clear from name plus body in a glance.
            `_positive_or_zero` accepts 0 and rejects negatives, and `_positive` rejects 0: the names say "positive or zero"
            for what is "not negative" and "positive" for what is "at least 1".
Change:     add the docstrings; rename `_positive_or_zero` to `_non_negative` and `_positive` to `_at_least_one` (both private to
            usage.py, not in module_map.json, no test imports them).
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-10: ask.py keeps its message constants below the code that uses them
Kind:       tidy
Where:      translatebot/commands/ask.py (`_NO_SYSTEM_OVERRIDE`, `_NO_SYSTEM_PERMISSION`, `_NO_HISTORY_ACCESS`, `_CLOSING_TAG`,
            `_SOURCES`, after `register`); a triple blank line after the imports
Evidence:   they are module constants used inside `register`'s handlers; every other commands/ module defines such constants at
            the top (helpers.py, glossary.py).
Change:     move them above `register`; one blank line fewer after the imports.
Risk:       none.
Status:     approved (decisions.md 2026-12-18 cleanup line)

## CL-DC-11: /stats lives in the glossary module
Kind:       tidy
Where:      translatebot/commands/glossary.py (`stats_command` inside `register`)
Evidence:   /stats has nothing to do with the glossary; it was added to glossary.py's register for lack of a better place.
Change:     new translatebot/commands/stats.py with its own `register(bot)`, called from `register_commands` right after
            glossary (same position in the tree); glossary.py's docstrings lose "/stats".
Risk:       none; the command name, options and reply are unchanged (check-scope UNCHANGED).
Status:     approved (decisions.md 2026-12-18 cleanup line)

## Notes from applying
- CL-DC-3: the two pin tests were rewritten to call `display_value(getattr(cfg, key))` instead of deleted, so the 0/False cases stay covered.
- CL-DC-4: tests of the migration (tests/multi/test_pipeline.py section, one test in test_isolation.py, `test_nothing_is_watched_any_more`) were
  deleted; `migrated_env` is gone from guild_config.json's dump (approval row in tasks/approved-changes/task-39.tsv).
  The server-scope keys OUTPUT_MODE and TRANSLATIONS_CHANNEL_ID are still read from .env into `cfg` though nothing uses those values
  any more; leaving that to a later cleanup (it is a settings-table question).

## Looked at and not proposed
- `_queued_settings`'s fallback (`pending.settings or self.settings_for(...)`): only tests queue a request without a snapshot; removing it
  means editing many tests for a two-line saving.
- `_server_wait` (api/client.py) clamps a wait that `_retry_after` (parsing.py) already clamped; tests build an APIError with an unclamped
  `retry_after`, so it is not dead.
- `_RETIRED_SETTINGS` (stores/guild_config.py) and `_LEGACY_FAILURE_PREFIXES` (context.py) look like leftovers but still serve data
  already on disk and old bot posts in channels.
- `_import_env_api_key` (first-run key import from .env): small, and the only way a fresh install gets its first key without a command.
- `main` in app.py (find-unused false positive: main.py calls it).
