# Task 41 report: 3/A bot core
Per finding (all in translatebot/bot/core.py unless noted):
- BT-10 fixed. Cause: the except blocks failed every request, including ones already handed on. _flush/_translate_queued keep an `owed` list (registered in new `_in_flight`); _post_translations(owed=) removes each request it delivered; _sort_batch(absorbed=) reports requests merged into a queued one. Proof: hunt test_flush_failure_does_not_fail_requests_already_queued.
- BT-11 fixed. Cause: the reaction was remembered even when its post failed. _deliver now remembers `_reaction_translated[id] = revision` only when the public post went up; _translate_reacted_message remembers only skips. Proof: hunt test_reaction_whose_post_failed_can_be_retried.
- BT-12 fixed (W3-10). Same change: any public post (auto too) marks the message for its revision, so the reaction check is silent. Proof: hunt test_reaction_on_an_auto_translated_message_does_not_repost.
- BT-16 fixed. Cause: only on_message_edit (cached messages). New on_raw_message_edit for uncached ones; `_translated` now stores the translated text to compare with; shared body is `_edited`. Proof: tests/regress/test_bt_16_uncached_edit.py.
- BT-17 fixed. _take_packed stops taking a group after its first item that doesn't fit. Proof: hunt test_take_packed_keeps_the_order_of_one_server.
- BT-18 fixed (W3-7). close() tells everyone waiting (batches, flushes, queue, in-flight; each interaction once, via _all_waiting) "⚠️ The bot is restarting; try again in a minute." (ephemeral followup), cancels batch windows and background tasks (not itself), closes the API session, saves stats. _enqueue after close tells the same. Proof: tests/regress/test_bt_18_shutdown_notice.py.
- BT-19 fixed. _deliver's re-queue goes through new _requeue_edited: a non-forced request runs _foreign_language; None drops it (requesters merged into it get a private forced one). Proof: hunt test_in_flight_message_edited_to_english_is_not_sent_again.
- BT-20 fixed. api/client.py: one lazy aiohttp session (`_http()`), `_post` is now an instance method, new `TranslationAPIClient.close()`, called by TranslateBot.close. Proof: tests/regress/test_bt_20_one_http_session.py.
- W3-1 done: `_posts`, `_delete_posts`, `_post_publicly` removed; deletes still drop waiting requests. BT-14 hunt test rewritten (renamed test_delete_during_the_send_leaves_the_post_up, asserts not deleted). BT-15 had no hunt test.

Tests changed (decision behind each):
- tests/pin/BT/test_core.py: _take_packed pin (BT-17); edit pin drops its `_posts` assert, bulk-delete test now pins posts stay, "post already gone" test removed (W3-1); test_reaction_uses_cache_after_auto_translation split into ..._after_auto_translation_does_nothing (W3-10) and ..._uses_cache_after_a_private_translation.
- tests/flow/test_flows.py: reaction test renamed ..._delete_leaves_the_post, asserts post stays (W3-1; main's instruction).
- tests/multi/test_isolation.py: MS-1 test drops `_posts` (docstring adjusted); test_deleting_a_message_deletes_only_its_own_servers_translations -> ..._leaves_every_servers_translations (W3-1; main's instruction).
- tests/regress/test_ms_1_tracked_messages_setting.py: `_posts` dropped from the list.
- tests/diff/probes_pin_bt.py: the "posts" key line deleted (main approved (a)).

Additions: TranslationAPIClient.close/_http/_session; TranslateBot.on_raw_message_edit, _edited, _all_waiting, _requeue_edited, _in_flight, _closing, _RESTARTING (class attribute). No new top-level names. Reply text: the W3-7 restart line. No snapshot changes.

Checks: `check` PASS (1281 passed, 1 skipped, 10 xfailed); check-seams PASS (25); pyflakes clean.
Scope (check-scope --label task-41): 3 areas, all core.py: _take_packed[bt], _take_packed[pin-bt] (BT-17); _post_translations[pin-bt]/requeued (BT-19: the probe's message edited to "changed" is no longer re-queued).

Assumptions: BT-12 implemented with `_reaction_translated` (public post per revision) rather than a revision in `_translated`, since a private (menu) translation must not block a public reaction; on_raw_message_edit handles only uncached messages (cached ones go to on_message_edit, so no double handling).
Open: test clients that are never closed (e.g. hunt test_hunt_client's closed_client) keep their session until GC; no warnings seen in check.
