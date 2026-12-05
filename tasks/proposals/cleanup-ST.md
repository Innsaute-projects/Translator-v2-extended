# Cleanup proposals, area ST (task 7)
Files: `stores/*`, `cache.py`, `context.py`, `api/keys.py`. Nothing below is applied; each waits for the user's answer.

Delete-unused: none. `scripts/find-unused.sh` (whole package) reports nothing in these files; every public method
has a caller outside its own file (`git grep` for each of `ready_at`, `next_name`, `invalidate`, `remember`,
`record_cache_hit`, `revoke`, `active`, `user_ids`, `locked_user_ids`, `can_use`, `set_access_enabled`, `disallow`,
`save_if_dirty`, `terms`, `status`, `normalize_endpoint`, `BoundedDict`). pyflakes is clean.

## CL-ST-1: a corrupt data file is replaced by an empty one at the next save, with no backup
Kind:       suspected-bug
Where:      translatebot/stores/base.py:JsonStore.__init__ / JsonStore.save
Evidence:   a file that fails to parse (or does not fit the store's shape) is logged and the store starts empty
            (pinned: `test_corrupt_file_logs_and_loads_empty`, `test_load_error_in_subclass_falls_back_to_empty`).
            The first later `save()` writes the empty state over the file, so a typo or a half-written file by hand
            loses the whole file (glossary, mutes, keys, ...).
Change:     before starting empty, copy the unreadable file to `<name>.bad` (once), so the data can be recovered.
Risk:       one extra file in `data/` after a load failure; nothing changes for healthy files.
Status:     deferred (decisions.md:22; goes to the batch-3 ST hunt, task 11)

## CL-ST-2: one malformed API key entry discards every key
Kind:       suspected-bug
Where:      translatebot/api/keys.py:ApiKeyStore.load
Evidence:   `ApiKey(**...)` raises `TypeError` for an entry without name/url/api_key/model; `load` has no per-entry
            guard, so `JsonStore.__init__` falls back to `load({})` and the bot starts with no keys
            (pinned: `test_store_load_with_a_missing_required_field_discards_all_keys`). Because
            `_import_env_api_key` only imports when the file is missing, and `/apikey add` or `remove` saves, the
            next change overwrites `api_keys.json` and the remaining good keys are gone.
Change:     skip an entry that does not fit (log which one) and keep the others.
Risk:       a malformed file now loads partially instead of not at all; only reachable by editing the file by hand.
Status:     deferred (decisions.md:22; goes to the batch-3 ST hunt, task 11)

## CL-ST-3: `stats.json` can hold language labels longer than 16 characters
Kind:       suspected-bug (answers the kickoff note on `by_language` "English (heavily misspelled chat slang)")
Where:      translatebot/stores/usage.py:StatsStore.record_translation
Evidence:   `record_translation` stores whatever label it gets. Today every label comes from
            `api/parsing.py:_result_from_entry`, which cuts it to `MAX_LANGUAGE_LABEL` (16); the only other
            `TranslationResult` constructions (`api/client.py`, `parsing.py`, `bot/core.py`) leave
            `source_language="unknown"`. So no current path can write a 39-character label: that key in the live
            file must come from an older version (the cut is in the baseline too, so from before it was added).
Change:     none recommended for the code. Optional: on `load`, merge or truncate keys longer than the limit so old
            data is tidied. Needs the user's wish, since it rewrites counts the `/stats` command shows.
Risk:       optional change alters what `/stats` lists for old data.
Status:     rejected (decisions.md:22; optional tidy rejected, no code change)

## CL-ST-4: `StatsStore.get` hands out the live `by_language` dict
Kind:       suspected-bug (latent; no caller changes it today)
Where:      translatebot/stores/usage.py:StatsStore.get
Evidence:   `{**_empty_stats(), **self.guilds.get(guild_id, {})}` is a shallow merge, so the returned `by_language`
            is the stored dict itself (pinned: `test_stats_get_fills_missing_keys_shallowly`). The only caller,
            `/stats` in `commands/glossary.py`, only reads it. A future caller that edits it would change the
            counters without marking the store dirty.
Change:     return a copy of `by_language`.
Risk:       none for current callers.
Status:     approved (decisions.md:20; applied)

## CL-ST-5: no-op `/translateunmute`-style calls leave empty entries in `notme.json`
Kind:       behaviour-change (minor)
Where:      translatebot/stores/guild.py:NotMeStore.set_locked
Evidence:   `set_locked(guild, user, False)` for a guild with no lock list creates `locked[guild] = set()` and
            returns False without saving; the next save of any change writes `"locked_users": {"<guild>": []}`
            (pinned: `test_notme_set_locked`). Harmless to readers, but the file collects empty lists for guilds
            nobody locked anyone in.
Change:     look the set up with `.get(guild_id, set())` first and only create it when something is added.
Risk:       the saved file no longer lists empty `locked_users` entries for such guilds.
Status:     approved (decisions.md:20; applied)
