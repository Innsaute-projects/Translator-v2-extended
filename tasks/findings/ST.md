# Findings, area ST (task 11): stores, cache.py, context.py, api/keys.py
Base 7d31947 (after the menu rework and per-user /ask prompts). Tests: `tests/hunt/ST/test_hunt_st.py`; probes:
`tests/diff/probes_hunt_st.py`. Every function in scope was read; 18 findings. Most severe first.
Read and pinned as correct (passing tests): atomic save (a failed save keeps the old file), mute expiry on read,
per-guild isolation of mutes, glossary and stats, thread/channel/server auto-translate order, the cache's per-language
keys, edit and revision staleness (a result begun before a bump is never served after it), per-user /ask prompts
(not applied to others; kept but suspended while access is off; deleted with the user), the daily quota reset.

## BH-ST-1: a fresh checkout has no `data/` directory and every save fails
Severity:   data-loss
Where:      translatebot/stores/base.py:JsonStore.save (and translatebot/config.py: DATA_DIR is never created)
Cause:      `data/` is git-ignored and nothing creates it; `save()` writes `data/<file>.tmp` and logs the error
Related:    BH-ST-7 (the caller is never told)
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_save_creates_the_data_directory_when_it_is_missing
Expected:   the first save creates the directory     Actual: "Failed to save ...: No such file or directory"; /password, /apikey add, /glossary add all answer success and are lost at restart
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-2: an unreadable data file is overwritten by the next save, with no copy kept
Severity:   data-loss
Where:      translatebot/stores/base.py:JsonStore.__init__ / JsonStore.save
Cause:      a load failure starts the store empty and the next save() writes that over the file (CL-ST-1)
Related:    BH-ST-3, BH-ST-4, BH-ST-6
Repro:      tests/hunt/ST/test_hunt_st.py::test_an_unreadable_file_stays_recoverable_after_the_next_save
Expected:   the old content is kept (e.g. `<name>.bad`)     Actual: the first save of any change erases it
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-3: a data file saved with a UTF-8 BOM is treated as corrupt
Severity:   data-loss
Where:      translatebot/stores/base.py:JsonStore.__init__ (`read_text(encoding="utf-8")`)
Cause:      `json.loads` rejects a leading BOM, which Windows editors add on save; `utf-8-sig` would accept both; then BH-ST-2 erases the file
Related:    BH-ST-2
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_file_with_a_utf8_bom_loads
Expected:   the file loads     Actual: "Failed to load", the store starts empty (all guilds deactivated, keys, mutes and glossary gone after the next save)
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-4: one malformed API key entry discards every key
Severity:   data-loss
Where:      translatebot/api/keys.py:ApiKeyStore.load
Cause:      no per-entry guard: `ApiKey(**...)` raises TypeError for an entry missing a required field, so `JsonStore.__init__` falls back to `load({})` (CL-ST-2)
Related:    BH-ST-2, BH-ST-5, BH-ST-6
Repro:      tests/hunt/ST/test_hunt_st.py::test_one_bad_entry_does_not_discard_the_other_keys
Expected:   the good keys load, the bad one is logged and skipped     Actual: no keys; the next /apikey add or remove saves and the good keys are gone
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-5: key fields are not type-checked, so a bad `interval` breaks key selection
Severity:   crash
Where:      translatebot/api/keys.py:ApiKeyStore.load, ApiKey.ready_at
Cause:      values from the file go into the dataclass unchecked; `"interval": "2"` loads, then `ready_at()` raises TypeError (str + float) in `ApiClient.acquire` (`min(idle, key=ApiKey.ready_at)`), i.e. in the dispatcher, for every translation
Related:    BH-ST-4
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_key_with_a_non_numeric_interval_cannot_break_the_dispatcher
Expected:   the entry is rejected or its interval defaulted     Actual: TypeError from ready_at()
Multi-server: no
Confidence: confirmed (failing test). Only reachable by editing the file by hand.

## BH-ST-6: one malformed guild entry discards the whole store
Severity:   data-loss
Where:      translatebot/stores/guild.py:AutoTranslateStore.load, MuteStore.load, GlossaryStore.load (also GuildAuthStore.load, StatsStore.load)
Cause:      `int(gid)` and the other conversions run in one comprehension with no per-entry guard; one bad key empties every guild's data
Related:    BH-ST-2, BH-ST-4
Repro:      tests/hunt/ST/test_hunt_st.py::test_one_bad_guild_entry_does_not_discard_every_guild (3 stores)
Expected:   the good guilds load     Actual: the store is empty; with BH-ST-2 the next save erases the file
Multi-server: yes (one guild's bad entry removes every guild's mutes, glossary or auto-translate settings)
Confidence: confirmed (failing test)

## BH-ST-7: a failed save is invisible to the command that caused it
Severity:   data-loss
Where:      translatebot/stores/base.py:JsonStore.save and every mutator (GuildAuthStore.authorize, GlossaryStore.add, MuteStore.mute, AskConfigStore.*, ApiKeyStore.add ...)
Cause:      `save()` returns False, but the mutators drop the result; GuildAuthStore.authorize even logs "has been authorized" after a failed write
Related:    BH-ST-1
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_failed_save_is_visible_to_the_caller
Expected:   the caller can tell (return value or exception) and the command can say "saved for now only"     Actual: None returned, success text shown; the change is lost at restart (disk full, read-only data dir)
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-8: /ask with `channel_history` reads history the asker may not read
Severity:   security
Where:      translatebot/context.py:gather_channel_history, called from translatebot/commands/ask.py:ask_command (CM)
Cause:      the bot reads the channel with its own permissions; unlike /translate (`_readable_channel`: View Channel + Read Message History) nothing checks the asker's permission, so a member who can see a channel but not its older history gets it summarised or quoted back
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_ask_channel_history_needs_the_askers_read_permission
Expected:   no history for an asker without Read Message History     Actual: the messages are put in the system prompt and can be returned
Multi-server: yes (any activated server where /ask is allowed)
Confidence: confirmed (failing test)

## BH-ST-9: `/autotranslate mute` with a huge duration crashes
Severity:   crash
Where:      translatebot/stores/guild.py:MuteStore.mute (cause also in translatebot/text.py:_parse_duration, TX)
Cause:      `_parse_duration` accepts any number of digits and the store adds it to `time.time()`; an int of 400 digits cannot become a float
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_huge_mute_duration_is_handled
Expected:   rejected or clamped with a message     Actual: OverflowError, the generic error reply, no mute. (Smaller huge values store a year-10^12 expiry that `/autotranslate list` shows as a broken `<t:...:R>`.)
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-10: `api_keys.json` (plain-text secrets) is created world-readable
Severity:   security
Where:      translatebot/stores/base.py:JsonStore.save (`write_text` then `os.replace`)
Cause:      the file mode is the process umask (0644 under the usual 022); no chmod 600 for the one file that holds API keys
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_the_api_key_file_is_not_readable_by_other_users
Expected:   mode 0600     Actual: 0644, so any local user of a shared host can read the keys
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-11: the daily /ask quota is one counter for the whole bot
Severity:   abuse
Where:      translatebot/stores/usage.py:AskConfigStore.use_daily_quota
Cause:      `use_daily_quota(limit)` takes no user or guild; `usage_count` is global
Related:    none (task 14 lists the /ask quota as a global to decide)
Repro:      tests/hunt/ST/test_hunt_st.py::test_one_user_cannot_use_up_the_daily_quota_of_everyone_else
Expected:   one user's calls do not lock the others out (or the design says so)     Actual: with ASK_DAILY_LIMIT=3, one allowed user's 3 calls make every other user's /ask answer "used all of today's calls" until midnight UTC
Multi-server: yes
Confidence: confirmed (failing test). The expectation is a design choice; the fix needs the user's decision.

## BH-ST-12: the glossary has no size or count limit
Severity:   abuse
Where:      translatebot/stores/guild.py:GlossaryStore.add (and commands/glossary.py:glossary_add, CM)
Cause:      every term is put into the system prompt of every translation call of that server (`render_prompt`) and shrinks `batch_budget`; neither the store nor the command bounds term length or count
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_the_glossary_cannot_grow_without_bound
Expected:   a cap     Actual: 500 terms of 1000 characters are all accepted (500 KB in every prompt: paid tokens on every call, and batches that no longer fit)
Multi-server: yes (any server admin spends the owner's API budget)
Confidence: confirmed (failing test)

## BH-ST-13: context trimming counts text the prompt never contains
Severity:   wrong-result
Where:      translatebot/context.py:_context_length / _trim_oldest (used by gather_context and gather_channel_history)
Cause:      the budget is spent on each message's full length, but `format_context` cuts every line to 500 characters; long messages therefore push all context out
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_context_trimming_counts_what_the_prompt_will_contain
Expected:   3 messages of 2000 characters (about 1550 formatted) fit a 2400-character budget     Actual: only the newest is kept (and none when it alone exceeds the budget)
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-14: one oversize entry flushes the whole translation cache
Severity:   perf
Where:      translatebot/cache.py:TranslationCache.put
Cause:      the eviction loop pops the oldest entries until the total fits; an entry larger than `max_chars` empties the cache and then itself
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_an_entry_too_big_for_the_cache_does_not_flush_the_others
Expected:   the oversize entry is not stored; the others stay     Actual: the cache is empty afterwards
Multi-server: no
Confidence: confirmed (failing test). Needs CACHE_MAX_CHARS below one message's size (default 20 000 000, so rare).

## BH-ST-15: a glossary change in one server invalidates the cache of every server
Severity:   perf
Where:      translatebot/cache.py:TranslationCache.get (revision is global); counter in translatebot/bot/core.py:TranslateBot.bump_revision (BT)
Cause:      one `bot.revision` for all guilds; `/glossary add|remove` and `/config` bump it
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_a_glossary_change_in_one_server_does_not_empty_the_cache_of_every_server
Expected:   only that server's entries go stale     Actual: every guild's cached translations are dropped on the next read
Multi-server: yes
Confidence: confirmed (failing test)

## BH-ST-16: unmuting a user whose mute already ran out says they were muted
Severity:   ux
Where:      translatebot/stores/guild.py:MuteStore.unmute
Cause:      `unmute` checks only that the key exists, not the expiry (expired entries are removed only by `is_muted`/`active`)
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_unmuting_a_user_whose_mute_already_ran_out_says_they_were_not_muted
Expected:   False ("was not muted")     Actual: True ("unmuted") for a mute that had already ended
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-17: `ApiKey` prints its secret
Severity:   security
Where:      translatebot/api/keys.py:ApiKey (dataclass `repr`)
Cause:      the generated `__repr__` includes `api_key`; any `%r`, f"{key!r}", traceback with locals or debug print leaks it (no current log line does)
Related:    none
Repro:      tests/hunt/ST/test_hunt_st.py::test_an_api_key_object_does_not_print_its_secret
Expected:   `field(repr=False)` on api_key     Actual: `ApiKey(name='key1', ..., api_key='sk-secret', ...)`
Multi-server: no
Confidence: confirmed (failing test)

## BH-ST-18: stores never drop state that can no longer be used
Severity:   cleanup
Where:      translatebot/stores/guild.py:AutoTranslateStore (channel overrides), MuteStore (expired entries of users never read again), GlossaryStore/StatsStore/MuteStore (guilds the bot left)
Cause:      nothing listens for channel deletion, and `on_guild_remove` revokes only the auth entry (`core.py:182`)
Related:    none
Repro:      steps: delete a channel that has an auto-translate override, or kick the bot; the entries stay in the files forever
Expected:   cleaned up (or kept on purpose so a re-invite restores them)     Actual: files only grow
Multi-server: yes (growth is per guild)
Confidence: likely (read, not run)

## Seen in other areas
- CM commands/ask.py:_channel_history_note: `.replace("</channel_history>", "")` is one pass, so `</channel_</channel_history>history>` becomes `</channel_history>` and ends the fence early (prompt injection through a channel message). Likely.
- CM commands/ask.py:ask_command: the daily quota is spent by `use_daily_quota` before the model call and never refunded when `bot.api.chat` fails or is rate-limited. Likely.
- CM/BT core.py:TranslateBot.ask_history: one list per user id, never pruned (each list is capped, the number of users is not). Likely, small.
- BT core.py:_sort_batch: `gather_context` (a channel `history` call or a reply-chain walk of up to MAX_CONTEXT_MESSAGES fetches) runs once per pending message, so a burst of N messages makes N history requests. Likely (rate limits).
- TX text.py:_parse_duration: no upper bound on the number (cause of BH-ST-9).

## Fake gaps
- The fakes do not model file permissions, a missing data dir or the umask; those tests build them directly.
