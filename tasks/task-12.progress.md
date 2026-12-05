# Task 12 progress (bug hunt BT) — STOPPED by coordinator (usage limit); resume from here
Plan: read bot/*, api/client.py; check CL-BT-1,2,3,6,7,8 + kickoff note (close); tests in tests/hunt/BT, findings in
tasks/findings/BT.md, extra probes tests/diff/probes_bt.py (areas suffixed [bt]); full check; check-scope --label task-12 --base 7d31947; commit; report.

## Done
- Read every function in scope (core.py, batching.py, embeds.py, client.py).
- tests/hunt/BT/test_hunt_core.py + test_hunt_client.py: 13 xfail(strict) tests + 4 passing pins. `scripts/check.sh tests/hunt/BT`
  PASS 3x (4 passed, 13 xfailed). With --runxfail each xfail fails at its final (intended) assertion.
- Committed (task 12 WIP commit).

## Next
1. Write tasks/findings/BT.md (format in plan.md) from the list below, most severe first; `## Seen in other areas`; `## Fake gaps`.
2. tests/diff/probes_bt.py (optional, small): e.g. translation_embed total length, _output_channel(dedicated None / other guild), _take_packed order, _recent_turns. Same interface as probes_pin_bt.py (ns, ns.build_bot, ns.run; dict PROBES).
3. Full `scripts/check.sh`, `scripts/check-scope.sh --label task-12 --base 7d31947`, commit, report (tasks/task-12.report.md), log built.

## Findings decided (id: severity | where | cause | test | multi-server)
- BH-BT-1 security | api/client.py:chat | `f"⚠️ Request failed: {exc}"` shows aiohttp text with API host:port; /ask can be public | test_hunt_client::test_ask_failure_reply_does_not_show_the_endpoint | no (CL-BT-3)
- BH-BT-2 security, likely | core.py:_output_channel | dedicated mode copies messages (Original field) from private/staff channels into the dedicated channel readable by more people | steps only | no
- BH-BT-3 security, likely | core.py:notify_log_channel | one global LOG_CHANNEL_ID gets alerts about every guild (channel ids, exception text) | steps | yes
- BH-BT-4 wrong-result | core.py:_output_channel | dedicated None -> channel None for every guild | test_missing_dedicated_channel_still_posts_in_the_source_channel | yes (CL-BT-1)
- BH-BT-5 wrong-result | embeds.py:translation_embed | parts truncated separately (4096+1024x3) > 6000 total -> HTTP 400, nothing posted / no followup | test_long_translation_with_a_note_is_still_posted | no (CL-BT-2)
- BH-BT-6 wrong-result | core.py:_sort_batch/_deliver | a newer edit doesn't replace an older edit still queued; stale ✏️ translation posted (in real discord.py `after` is a fresh Message, so the stale entry's content even matches its text) | test_superseded_edit_is_not_posted | no
- BH-BT-7 wrong-result | core.py:translate_message (+_translate_queued) | record_api_call even when no request went out (no key) | test_api_calls_not_counted_without_a_request | no (CL-BT-7)
- BH-BT-8 wrong-result | core.py:bump_revision/revision | one global revision: glossary/config change in guild B invalidates cache and re-opens reactions in guild A (extra calls, duplicate posts) | test_glossary_change_in_one_server_does_not_reopen_reactions_in_another | yes
- BH-BT-9 abuse, likely | core.py:on_raw_reaction_add/on_message_edit | no per-user limit: reacting to many messages / repeated edits (>batch window apart) = one API call + one public post each | steps | no
- BH-BT-10 ux | core.py:_flush (+_translate_queued) | except fails all batch.messages incl. those already queued/delivered; non-HTTP error (aiohttp.ServerDisconnectedError) from a cached post | test_flush_failure_does_not_fail_requests_already_queued | no (CL-BT-6)
- BH-BT-11 ux | core.py:_translate_reacted_message | remembered for the revision even if the post failed (Forbidden / dedicated missing); re-react does nothing | test_reaction_whose_post_failed_can_be_retried | no (related BH-BT-4)
- BH-BT-12 ux | core.py:_translate_reacted_message | reaction on an already auto-translated message reposts (cache hit, 🔦 duplicate; pinned in tests/pin/BT/test_core.py::test_reaction_uses_cache_after_auto_translation) | test_reaction_on_an_auto_translated_message_does_not_repost | no
- BH-BT-13 ux | core.py:_translate_reacted_message | IGNORED_USER_IDS not checked on reactions (intent to confirm with user) | test_reaction_skips_ignored_users | no (CL-BT-8)
- BH-BT-14 ux (privacy) | core.py:_deliver/_post_publicly | delete arriving during channel.send: _delete_posts finds nothing, post remembered afterwards and stays | test_delete_during_the_send_still_removes_the_post | no
- BH-BT-15 ux (privacy), likely | core.py:_posts | posts tracked in memory only (BoundedDict 5000, shared by all guilds): after a restart deleting a message leaves its translation incl. Original text | steps | yes (shared bound)
- BH-BT-16 ux, likely | core.py:on_message_edit | relies on discord.py message cache (max_messages default 1000, all guilds; state.py:192, parse_message_update only dispatches message_edit for cached msgs) while _translated keeps 5000 -> older edits never re-translated | steps | yes
- BH-BT-17 ux | core.py:_take_packed | a later smaller item overtakes an earlier one that didn't fit -> posts out of order | test_take_packed_keeps_the_order_of_one_server | no
- BH-BT-18 ux, likely | core.py:close | SIGTERM: pending batches/queue/in-flight calls cancelled by asyncio.run teardown, deferred requesters never answered; stats recorded after the save lost (kickoff note) | steps | no
- BH-BT-19 perf | core.py:_deliver | re-enqueue of an edited in-flight message skips _auto_translate_applies/detect_foreign_language (edited to English -> extra call) | test_in_flight_message_edited_to_english_is_not_sent_again | no
- BH-BT-20 perf, likely | api/client.py:_post | new aiohttp.ClientSession (new TCP/TLS) per request | steps | no
Seen in other areas: CM commands/apikey.py remove text says "translation is paused" but the dispatcher drops the queue (failed) when no key; CM context-menu cached path does not mark _translated / record_translation.
Fake gaps: FakeDiscord.edit passes the same object as `after`; discord.py 2.7.1 passes a fresh Message and updates the cached one in place. No discord.py message cache (max_messages) modelled.
Not a finding: CL-BT-4 (decisions.md 21).

Open questions: none
Last check: scripts/check.sh tests/hunt/BT PASS (4 passed, 13 xfailed); full check not run yet
