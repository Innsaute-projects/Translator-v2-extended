# Bug hunt findings: BT (bot/*, api/client.py), task 12

Scope read in full: `translatebot/bot/{batching,embeds,core}.py`, `translatebot/api/client.py` (code at 7d31947).
Inputs: CL-BT-1, 2, 3, 6, 7, 8 (cleanup-BT.md) became BH-BT-4, 5, 1, 10, 7, 13. CL-BT-4 is intended (decisions.md 21) and is
not a finding. The kickoff note about `close()` is BH-BT-18.
Tests: `tests/hunt/BT/test_hunt_core.py` and `tests/hunt/BT/test_hunt_client.py`. Each xfail test fails at its last
assertion when run with `--runxfail`, which shows the bug.

## BH-BT-1: /ask failure replies show the raw exception text, including the API host and port
Severity:   security
Where:      translatebot/api/client.py:TranslationAPIClient.chat
Cause:      `return f"⚠️ Request failed: {exc}"` puts the exception text of the last key into the user-facing reply
Related:    CL-BT-3
Repro:      tests/hunt/BT/test_hunt_client.py::test_ask_failure_reply_does_not_show_the_endpoint
Expected:   a fixed failure text; the details go to the log only     Actual: "⚠️ Request failed: Cannot connect to host 127.0.0.1:9 ssl:default [...]"; with `/ask public:true` the whole channel sees it
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-2: Dedicated-channel mode copies messages from private channels into the dedicated channel
Severity:   security
Where:      translatebot/bot/core.py:TranslateBot._output_channel
Cause:      the post target ignores who can read the source channel; the embed carries the full Original text and a jump link
Related:    none
Repro:      OUTPUT_MODE=dedicated_channel and TRANSLATIONS_CHANNEL_ID=#translations (readable by everyone). Auto-translation is on for the server and also covers a staff-only channel. A foreign-language message in the staff channel (or a 🌐 reaction there) is posted in #translations with its original text.
Expected:   content from a channel is not posted somewhere with a wider audience (post in the source channel, or skip it)     Actual: posted in the dedicated channel
Multi-server: no
Confidence: likely (read, not run)

## BH-BT-3: Every server's operator alerts go to one global log channel
Severity:   security
Where:      translatebot/bot/core.py:TranslateBot.notify_log_channel (callers: _fail_all, _alert_post_failure, TranslationAPIClient._record_failure)
Cause:      LOG_CHANNEL_ID is process-global, so alerts about guild B (channel ids, "Translation batch failed in <#id>: <exception text>") go to guild A's channel
Related:    BH-BT-8 (the same global-state pattern); task 14 inventory
Repro:      LOG_CHANNEL_ID in guild 111. Make a send fail with Forbidden in a channel of guild 222: the alert "⚠️ Missing permission to send messages in <#4001>." is posted in guild 111.
Expected:   alerts about a server go to that server's log channel (or only to the bot owner)     Actual: all of them go to one server's channel
Multi-server: yes
Confidence: likely (read, not run)

## BH-BT-4: A missing dedicated channel silences public translations in every server
Severity:   wrong-result
Where:      translatebot/bot/core.py:TranslateBot._output_channel
Cause:      `if dedicated is None: channel = None` applies to every guild, not just the one the dedicated channel belongs to
Related:    CL-BT-1, BH-BT-11
Repro:      tests/hunt/BT/test_hunt_core.py::test_missing_dedicated_channel_still_posts_in_the_source_channel
Expected:   other servers keep posting in their source channel (as the _post_translations docstring says)     Actual: nothing is posted anywhere; the model call is still made
Multi-server: yes
Confidence: confirmed (failing test)

## BH-BT-5: A translation embed over Discord's 6000-character total is never posted
Severity:   wrong-result
Where:      translatebot/bot/embeds.py:translation_embed
Cause:      each part is truncated to its own limit (4096 + 3 x 1024 + Source + author), with no cap on the total
Related:    CL-BT-2
Repro:      tests/hunt/BT/test_hunt_core.py::test_long_translation_with_a_note_is_still_posted
Expected:   the embed is shortened to fit and posted     Actual: HTTP 400; auto-translations are only logged, and a menu requester gets no answer at all
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-6: A newer edit does not replace an older edit still in the queue, so a stale translation is posted
Severity:   wrong-result
Where:      translatebot/bot/core.py:TranslateBot._sort_batch, TranslateBot._deliver
Cause:      `_sort_batch` keeps the queued entry when the new request is `updated`, and `_deliver` never re-checks `updated` entries
Related:    BH-BT-19
Repro:      tests/hunt/BT/test_hunt_core.py::test_superseded_edit_is_not_posted
Expected:   only the latest text is translated and posted     Actual: two ✏️ posts; the first translates text that no longer exists (in real discord.py the edit event's `after` is a fresh Message, so the stale entry's content even matches its text)
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-7: api_calls counts calls that never reached the API
Severity:   wrong-result
Where:      translatebot/bot/core.py:TranslateBot.translate_message
Cause:      `record_api_call` runs whatever the outcome, including "no API key available" (no request sent)
Related:    CL-BT-7
Repro:      tests/hunt/BT/test_hunt_core.py::test_api_calls_not_counted_without_a_request
Expected:   /stats api_calls unchanged when nothing was sent     Actual: +1 per reaction or /translate while no key is usable
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-8: One global config revision: a change in one server makes every server's cache stale and re-opens its reactions
Severity:   wrong-result
Where:      translatebot/bot/core.py:TranslateBot.bump_revision (bot.revision, used by translate_message, _sort_batch, on_raw_reaction_add)
Cause:      the revision that marks cached translations and reaction translations is a single process-wide counter
Related:    BH-BT-3, BH-BT-12; task 14 inventory (`bot.revision`)
Repro:      tests/hunt/BT/test_hunt_core.py::test_glossary_change_in_one_server_does_not_reopen_reactions_in_another
Expected:   `/glossary add` in guild 222 does not change guild 111     Actual: a second 🌐 on an already-translated guild-111 message makes a new API call and posts a second public translation
Multi-server: yes
Confidence: confirmed (failing test)

## BH-BT-9: No per-user limit on reaction or edit translations
Severity:   abuse
Where:      translatebot/bot/core.py:TranslateBot.on_raw_reaction_add, TranslateBot.on_message_edit
Cause:      the only limits are "once per message and revision" (reactions) and the batch window (edits); range translation has cooldowns, these paths have none
Related:    BH-BT-8 (any revision bump re-opens every reaction)
Repro:      One member reacts 🌐 to 50 foreign messages in an auto-off channel: 50 API calls and 50 public posts. Or the author of a translated message edits it every 10 s: one call and one new public ✏️ post per edit (the old posts stay, decisions.md 21).
Expected:   a per-user cooldown or quota (the size is the user's call)     Actual: unlimited calls and posts
Multi-server: no
Confidence: likely (read, not run)

## BH-BT-10: A failure in _flush tells requesters whose messages were already queued that theirs failed, and then answers them anyway
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._flush (same pattern in TranslateBot._translate_queued)
Cause:      the `except` calls `_fail_all(batch.messages)` for every entry, including the ones already handed to the queue (or, in _translate_queued, already delivered)
Related:    CL-BT-6
Repro:      tests/hunt/BT/test_hunt_core.py::test_flush_failure_does_not_fail_requests_already_queued (a cached post raises aiohttp.ServerDisconnectedError, which is not an HTTPException)
Expected:   only entries not yet handed on are failed     Actual: the menu requester gets "❌ Something went wrong…" and then the translation
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-11: A reaction whose post failed counts as done, so reacting again does nothing
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._translate_reacted_message
Cause:      `_reaction_translated.remember` runs after `_post_translations` whether or not anything was posted (Forbidden, dedicated channel missing)
Related:    BH-BT-4
Repro:      tests/hunt/BT/test_hunt_core.py::test_reaction_whose_post_failed_can_be_retried
Expected:   after the permission is fixed, a new 🌐 posts the translation     Actual: ignored until the next revision bump
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-12: Reacting to an auto-translated message posts the same translation again
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._translate_reacted_message
Cause:      the reaction check looks only at `_reaction_translated`, not at `_translated`/`_posts` (it is a cache hit, so the result is a duplicate 🔦 post)
Related:    BH-BT-8. Currently pinned as is by tests/pin/BT/test_core.py::test_reaction_uses_cache_after_auto_translation, which must change with the fix.
Repro:      tests/hunt/BT/test_hunt_core.py::test_reaction_on_an_auto_translated_message_does_not_repost
Expected:   no second public post of the same translation     Actual: a second (🔦) post
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-13: Reactions translate messages from IGNORED_USER_IDS
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._translate_reacted_message
Cause:      the reaction path skips only bot authors; auto-translation also skips IGNORED_USER_IDS
Related:    CL-BT-8
Repro:      tests/hunt/BT/test_hunt_core.py::test_reaction_skips_ignored_users
Expected:   (if "ignored" means never translated, which the user should confirm) no call and no post     Actual: translated and posted
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-14: A message deleted while its translation is being sent keeps the translation
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._deliver, TranslateBot._post_publicly
Cause:      `_deleted` is checked before the `channel.send` await; `_delete_posts` runs during it and finds nothing, and the post is recorded afterwards
Related:    BH-BT-15
Repro:      tests/hunt/BT/test_hunt_core.py::test_delete_during_the_send_still_removes_the_post
Expected:   the post is deleted (privacy: the embed holds the deleted text)     Actual: it stays
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-15: Translation posts are tracked only in memory, so after a restart deleting a message leaves its translation up
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot.__init__ (`_posts`, BoundedDict(MAX_TRACKED_MESSAGES))
Cause:      message -> post ids live in process memory, bounded to 5000 for all servers together
Related:    BH-BT-14
Repro:      A message is auto-translated, the bot restarts, then the author deletes the message: the translation (with the Original field) stays. The same happens without a restart once 5000 newer posted messages (all servers) have pushed it out.
Expected:   deleting a message removes its translation     Actual: the translation stays (privacy)
Multi-server: yes (one bound shared by every server)
Confidence: likely (read, not run)

## BH-BT-16: Edits of messages no longer in discord.py's message cache are never re-translated
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot.on_message_edit
Cause:      uses `on_message_edit`, which discord.py 2.7.1 fires only for cached messages (state.py parse_message_update; max_messages default 1000, all servers together), while `_translated` remembers 5000
Related:    none
Repro:      Translate a message. After 1000 further messages anywhere the bot is, edit it: no ✏️ re-translation (only on_raw_message_edit fires).
Expected:   edits of any message in `_translated` are re-translated (use on_raw_message_edit)     Actual: silently skipped
Multi-server: yes (busier with more servers)
Confidence: likely (read, not run)

## BH-BT-17: A later, smaller message can overtake one that did not fit, so translations post out of order
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot._take_packed
Cause:      the loop keeps taking later items of the same guild after one item did not fit the budget
Related:    none
Repro:      tests/hunt/BT/test_hunt_core.py::test_take_packed_keeps_the_order_of_one_server
Expected:   stop at the first item of the guild that does not fit     Actual: [first, small] taken, the big earlier one left for a later call
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-18: Shutdown drops queued and in-flight translations, and the users waiting are never told
Severity:   ux
Where:      translatebot/bot/core.py:TranslateBot.close
Cause:      close() only saves stats and calls super().close(); open batches, the queue, the dispatcher and the in-flight `_translate_queued` tasks are cancelled by asyncio.run's teardown
Related:    kickoff split note (BT close)
Repro:      Right-click Translate (deferred "thinking…"), then SIGTERM before the reply arrives: the interaction never gets an answer and the queued auto-translations vanish. Stats recorded after close()'s save are also lost.
Expected:   pending requesters are told (e.g. "restarting, try again"); in-flight work is drained or cancelled explicitly     Actual: silent loss
Multi-server: no
Confidence: likely (read, not run)

## BH-BT-19: Re-queueing a message edited while being translated skips the checks an edit event makes
Severity:   perf
Where:      translatebot/bot/core.py:TranslateBot._deliver
Cause:      the "content changed since" path calls `_enqueue` directly, without `_auto_translate_applies` and `detect_foreign_language` (on_message_edit does both)
Related:    BH-BT-6
Repro:      tests/hunt/BT/test_hunt_core.py::test_in_flight_message_edited_to_english_is_not_sent_again
Expected:   a message edited to English (or whose author was muted meanwhile) is not sent again     Actual: a second API call
Multi-server: no
Confidence: confirmed (failing test)

## BH-BT-20: Every API request opens a new HTTP session
Severity:   perf
Where:      translatebot/api/client.py:TranslationAPIClient._post
Cause:      `aiohttp.ClientSession` is created per request, so there is no connection reuse (a new TCP and TLS handshake each call)
Related:    none
Repro:      Read: `async with aiohttp.ClientSession(...)` inside `_post`.
Expected:   one session per client (closed in TranslateBot.close)     Actual: one per call
Multi-server: no
Confidence: likely (read, not run)

## Seen in other areas
- CM translatebot/commands/apikey.py (remove): "No keys left — translation is paused until you add one." In fact the dispatcher drops the queue with failures when no key is usable (core._dispatch_loop), so nothing is paused.
- CM translatebot/commands/translate.py (Translate menu, cached path): answers from the cache without `bot._translated.remember` / `stats.record_translation`, unlike the queued path (core._deliver).

## Fake gaps
- `FakeDiscord.edit` passes the same Message object as `before`'s successor `after`. discord.py 2.7.1 passes a fresh Message built from the update and updates the cached one in place.
- discord.py's message cache (`max_messages`) is not modelled: every edit reaches on_message_edit (see BH-BT-16).
