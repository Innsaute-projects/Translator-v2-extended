# Wave 3 findings re-checked against 0baa23f (branch restructure)

Method: every hunt test run with `scripts/check.sh <file> --runxfail` (so the real failure shows); failure reasons match each finding. Findings without a test were checked by reading the code. Nothing was fixed or edited. Counts: present 22, partly 0, fixed 0, moot 0 (of 22). Fix ideas corrected for BT-12, BT-16, BT-17, BT-19 and TX-15.
Hunt files: tests/hunt/{TX/test_hunt_config.py, TX/test_hunt_text.py, ST/test_hunt_st.py, BT/test_hunt_core.py, CM/test_hunt_moderation_glossary.py, CM/test_hunt_translate.py, CM/test_hunt_ask_admin.py}.
Side note: test_long_translation_with_a_note_is_still_posted (BT-5, kept xfail on purpose, decisions W2-5) also fails under --runxfail: expected, not a wave-3 item.

## TX-15 language option goes into the system prompt as typed
Status: present (changed in shape)
Where now: translatebot/text.py:_normalize_language_arg (length check only, 30 chars); translatebot/prompts.py:render_prompt -> config.py:language_name
Evidence: read. language_name() returns any label that is not a known code "as typed" (its docstring says so on purpose: "cantonese", "pt-BR", "klingon"). So "french. ignore the rules" is still put into the system text. Task 38/P1 added "Name (code)" only for known codes; free text still passes through raw.
Changed by: P1 (name and code), task 38 (TARGET_LANGUAGE_CODES); neither validates.
Fix idea: kept, but still needs the decision "free text is allowed"; cheapest safe form is to JSON-quote or fence the typed label in render_prompt (as glossary terms already are), and refuse control characters/newlines in _normalize_language_arg.

## TX-17 FORCE_TRANSLATE_EMOJI accepts non-emoji
Status: present
Where now: translatebot/config.py:_force_emoji (line ~347)
Evidence: test_force_emoji_refuses_text_and_several_emoji fails with `['!!', '日本語', '😀😀'] == []` (accepted values).
Changed by: nothing (task 40 only added the setting's description).
Fix idea: kept (accept one grapheme cluster or custom emoji; reject the rest).

## TX-18 numeric-ID setting leaks int() error
Status: present
Where now: translatebot/config.py:_optional_id (line ~327; `str.isdigit()` then `int()`)
Evidence: test_optional_id_reason_is_the_friendly_one fails: got "invalid literal for int() with base 10: '²'", wanted "must be a numeric ID".
Changed by: nothing.
Fix idea: kept (use `value.isascii() and value.isdigit()`, or catch ValueError and raise the friendly one).

## TX-19 timestamps and slash-command mentions not removed before detection
Status: present
Where now: translatebot/text.py:_clean_for_detection (patterns _URL_RE, _MENTION_RE, _INLINE_EMOJI_RE, _CODE_RE; line 41)
Evidence: test_timestamps_and_command_mentions_are_ignored_by_detection fails: `'</ask:123456789>' == ''`. The detector is now lingua (task 38) but the cleaner is unchanged, so the leftover text still reaches it; a text with letters but no detectable language now counts as foreign ("unknown", task 38), so a bare `</ask:123>` could now be sent to the model as "unknown" rather than as a guessed language. Not re-run through lingua (cannot run Python outside pytest).
Changed by: task 38 (worse in one way: "unknown" counts as foreign).
Fix idea: kept; add `<t:\d+(?::[a-zA-Z])?>` and `</[\w -]+:\d+>` patterns to the cleaner.

## ST-14 oversize entry flushes the whole cache
Status: present
Where now: translatebot/cache.py:TranslationCache.put (line 60)
Evidence: test_an_entry_too_big_for_the_cache_does_not_flush_the_others fails: `assert 0 == 4` (len of cache).
Changed by: nothing.
Fix idea: kept (return without storing when the entry alone is over max_chars).

## ST-16 unmute of an already-expired mute says "unmuted"
Status: present
Where now: translatebot/stores/guild.py:MuteStore.unmute (line 153)
Evidence: test_unmuting_a_user_whose_mute_already_ran_out_says_they_were_not_muted fails: `assert True is False`.
Changed by: nothing.
Fix idea: kept (call `is_muted` first, or compare the expiry to time.time()).

## ST-18 stores never drop unusable state
Status: present
Where now: translatebot/bot/core.py:on_guild_remove (line 399, still only `self.auth.revoke`); no on_guild_channel_delete / on_thread_delete anywhere in translatebot/.
Evidence: read (grep for the events returns only on_guild_remove). Also applies to GuildConfigStore per-server settings and StatsStore/GlossaryStore/MuteStore entries of a left guild.
Changed by: nothing.
Fix idea: kept, but it is a decision (keep for re-invite, or purge). Suggested: purge channel overrides on channel/thread delete; leave per-guild data on guild remove (a re-invite restores it), and prune expired mutes in MuteStore.load.

## BT-10 _flush / _translate_queued fail requests already handed on
Status: present
Where now: translatebot/bot/core.py:TranslateBot._flush (except block, line ~650) and _translate_queued (except block, line ~764)
Evidence: test_flush_failure_does_not_fail_requests_already_queued fails: requester gets "❌ Something went wrong..." in addition to the translation.
Changed by: BT-6 edit queue added `prepared`/`taken` to _flush (it now fails `batch.messages + taken`, still including entries already in self._queue); cause unchanged.
Fix idea: kept; track which pendings were queued (`live`) or delivered and fail only the rest (in _flush: fail `new_entries` not yet extended into _queue / cached entries not yet posted; in _translate_queued: only entries _post_translations had not reached).

## BT-11 reaction whose post failed counts as done
Status: present
Where now: translatebot/bot/core.py:TranslateBot._translate_reacted_message (line 548; `_reaction_translated.remember` at the end)
Evidence: test_reaction_whose_post_failed_can_be_retried fails: `assert 0 == 1` (nothing sent on retry). `_post_translations` returns None, so the method cannot tell.
Changed by: nothing.
Fix idea: kept, with one more step: make `_post_translations` (or `_deliver`) report whether anything was delivered and remember only on success.

## BT-12 reacting to an auto-translated message reposts
Status: present
Where now: translatebot/bot/core.py:on_raw_reaction_add (check on `_reaction_translated`) and _translate_reacted_message
Evidence: test_reaction_on_an_auto_translated_message_does_not_repost fails: `assert 2 == 1` (two posts). The pin tests/pin/BT/test_core.py::test_reaction_uses_cache_after_auto_translation still exists and still pins this.
Changed by: nothing. `_translated` still holds only ids (no revision), so it cannot answer "posted for this revision".
Fix idea: corrected: the stale-check needs the revision, so store it (`self._translated.remember(message_id, settings.revision)`) and skip a reaction when `_translated.get(id) == settings.revision` and the post is in `_posts`; update the pin with the fix.

## BT-14 delete during the send keeps the post
Status: present
Where now: translatebot/bot/core.py:_deliver (`_deleted` check, line ~853) and _post_publicly (records the post after the send)
Evidence: test_delete_during_the_send_still_removes_the_post fails: `[False] == [True]`.
Changed by: nothing.
Fix idea: kept: after `_send_public` returns, re-check `message_id in self._deleted` and delete the new post at once (before/instead of recording it).

## BT-15 posts tracked only in memory
Status: present
Where now: translatebot/bot/core.py:TranslateBot.__init__ (`self._posts = BoundedDict(MAX_TRACKED_MESSAGES)`, config.py:115 default 5000)
Evidence: read; `_delete_posts` pops from `_posts` only. Nothing persists it.
Changed by: nothing.
Fix idea: kept as a decision (persist message->post ids in a small JsonStore, or accept the limit and document it). If persisted, bound per guild, not globally.

## BT-16 edits of messages outside discord.py's cache not re-translated
Status: present
Where now: translatebot/bot/core.py:TranslateBot.on_message_edit (line 426); no on_raw_message_edit exists
Evidence: grep for on_raw_message_edit: none. The handler also compares `before.content == after.content`, which a raw event cannot supply.
Changed by: BT-6 edit queue built more on this handler (held edits) but still only on the cached event.
Fix idea: corrected: add on_raw_message_edit for messages in `_translated`; because `_translated` holds only ids there is no "before", so compare the fetched content with the text stored in `self.cache` (or store the translated text in `_translated`), then share the rest of on_message_edit's body.

## BT-17 later smaller message overtakes one that did not fit
Status: present
Where now: translatebot/bot/core.py:TranslateBot._take_packed (line 723)
Evidence: test_take_packed_keeps_the_order_of_one_server fails: one extra item taken (the small later one).
Changed by: task 37/P6 (first item always taken, alone if over budget) and one-server-per-call decision; loop still `continue`s past a non-fitting item.
Fix idea: corrected: after the first same-guild/same-settings item that does not fit, stop taking further items of that group (set a `closed` flag), keep items of other guilds/settings eligible.

## BT-18 shutdown drops queued and in-flight work silently
Status: present
Where now: translatebot/bot/core.py:TranslateBot.close (line 253: only stats save + super().close())
Evidence: read. No draining of `_batches`, `_queue`, `_preparing`, `_background`; no `_tell_requesters` on close.
Changed by: nothing.
Fix idea: kept: in close(), cancel batch tasks, tell every requester in `_batches`/`_queue`/`_preparing` ("restarting, try again") via _tell_requesters, cancel/await `_background`, then save stats last.

## BT-19 re-queue of an in-flight edited message skips the edit checks
Status: present
Where now: translatebot/bot/core.py:_deliver (`if pending.message.content != text and not pending.updated:` -> `_enqueue`, line ~868)
Evidence: test_in_flight_message_edited_to_english_is_not_sent_again fails: `assert 2 == 1` (two API requests).
Changed by: BT-6 edit queue (added _waiting_request and the held-edit logic) did not touch this path; on_message_edit now has `_edit_language` that this path could reuse.
Fix idea: corrected: call the existing `self._edit_language(pending.message)` in this branch; if it returns None drop the re-queue and post nothing (or post the stale result is wrong, so notify requesters), else enqueue with that language.

## BT-20 a new HTTP session per request
Status: present
Where now: translatebot/api/client.py:TranslationAPIClient._post (line 145, a staticmethod creating `aiohttp.ClientSession` each call)
Evidence: read, line 148.
Changed by: task 35 (BT-7 call counting) changed `complete`/`on_sent` but not `_post`.
Fix idea: kept: one lazily created session per client, closed in TranslateBot.close (also makes close() a place to do the BT-18 work).

## CM-11 /autotranslate list cuts a line and says "...and N total"
Status: present
Where now: translatebot/commands/moderation.py:_field_value (line 168)
Evidence: test_autotranslate_list_cuts_at_a_line_and_counts_the_rest fails: half line "`700000000000000018` (left server) (indefinit".
Changed by: nothing.
Fix idea: kept (add whole lines while under the budget, then "...and N more").

## CM-12 range cooldown says "wait 0s"
Status: present
Where now: translatebot/commands/translate.py:translate_range_command (`remaining = int(...)`, line ~110)
Evidence: test_range_cooldown_never_says_wait_0s fails: "wait 0s" vs "wait 1s".
Changed by: nothing (the per-user on-demand cooldown was unified in tasks for D4; the range cooldown is separate and unchanged).
Fix idea: kept (math.ceil); update the pin in tests/pin/CM/test_translate.py.

## CM-13 /apikey list fails with more than 25 keys
Status: present
Where now: translatebot/commands/apikey.py:apikey_list
Evidence: test_apikey_list_answers_with_more_than_25_keys fails: HTTPException 400 "28 embed fields (max 25)".
Changed by: nothing.
Fix idea: kept (chunk keys into several embeds of at most 25 fields / about 5000 characters; Discord allows 10 embeds per message).

## CM-14 channel override can never be cleared
Status: present
Where now: translatebot/commands/moderation.py:autotranslate_channel (on/off choices only); stores/guild.py:AutoTranslateStore has set_channel/set_excluded but no remover
Evidence: read; no "clear" choice in `on_off`, no store method deleting a channel entry.
Changed by: nothing.
Fix idea: kept: add a third choice "inherit" to `autotranslate channel` and `AutoTranslateStore.clear_channel`; combine with the ST-18 clean-up on channel delete.

## CM-15 /askallow remove keeps the user's /ask conversation
Status: present
Where now: translatebot/commands/ask.py:askallow_command (remove branch, line ~150)
Evidence: test_askallow_remove_forgets_the_users_conversation fails: `206 in bot.ask_history`.
Changed by: CM-7 (task 34) changed how history is stored on failure, not removal.
Fix idea: kept: `bot.ask_history.pop(user.id, None)` in the remove branch.

# New findings

## NEW-1: /apikey remove says translation is "paused"; it fails queued messages instead
Severity: ux
Where: translatebot/commands/apikey.py:apikey_remove (the "No keys left - translation is paused until you add one." note) vs translatebot/bot/core.py:_dispatch_loop
Cause: with no usable key `self.api.acquire()` returns None and the dispatcher drops the whole queue with failures (`"No API key available; dropping %d queued message(s)."`, then `_post_translations(... failed=True)`); nothing is paused.
Repro: remove the last key while messages are queued, or let a message arrive with no key: requesters get "Couldn't translate that right now", auto-translations are silently dropped.
Expected: the note says translation stops (or the dispatcher keeps the queue until a key is added).
Confidence: confirmed by code reading (already listed under "Seen in other areas" of BT.md; no test).
