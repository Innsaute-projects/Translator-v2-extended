# Task 35 report: 2/B bot core, /translate, /ask

- BH-BT-6 fixed. Cause: `_sort_batch` kept the queued entry when a new edit arrived, and `_deliver` posted an updated entry whose text was stale. Fix: `TranslateBot._sort_batch` merges the edit into the queued entry and rebuilds that entry with the latest text. `_deliver` drops a result when a request with newer text is waiting (open batch or queue); its requesters join that request (new `_waiting_request`). Tests: hunt `test_superseded_edit_is_not_posted`, regress `tests/regress/test_bt_6_in_flight_edit.py` (fails without the `_deliver` part).
- BH-BT-7 fixed. Cause: callers counted after the call whatever happened. Fix: `complete` raises the new `NoKeyAvailable(APIError)` when no request went out. `translate_batch`/`translate_single` take `on_sent=` and call it once when the call reached the API (success, or a request sent that failed). The callers passing `on_sent=lambda: stats.record_api_call(gid)` are `TranslateBot.translate_message` (reactions, /translate message), `TranslateBot._translate_queued` (batch path), `_translate_text_or_message` (/translate text, and message with a query) and `_translate_range_messages` (range). A failover across keys still counts once. Test: hunt `test_api_calls_not_counted_without_a_request`.
- BH-BT-21 fixed (W2-9). `notify_log_channel` writes every alert it could not post (no channel, or the send failed) as a console warning with the server id, via the new `_log_unposted_alert`. It never tries another channel, and the existing BT-3 routing is unchanged. Test: `tests/regress/test_bt_21_unposted_alert_logged.py`.
- BH-CM-6 fixed (W2-6). `_fetch_range` compares both links' channels (a bare ID means the current channel) and replies "❌ Both messages must be in the same channel." Test: hunt `test_range_with_links_from_two_channels_is_refused`.
- BH-CM-10 fixed. `_translate_range` calls `stats.record_translation(guild_id, source_language)` for each line shown, cached lines included, after sending. Test: hunt `test_range_translations_count_in_the_server_stats`.
- BH-CM-7 fixed (W2-7, Q1/Q1b approved). `chat` returns `ChatReply(text, failed)`. A failed request, a timeout or an empty answer is `failed`. `ask_command` reserves the call as before and gives it back with the new `AskConfigStore.give_back_daily_quota(user_id, day)`; the failure text is shown but not stored in the history. Tests: hunt `test_a_failed_ask_is_not_charged_or_kept_in_history`, `tests/regress/test_cm_7_give_back_quota.py`.
- BH-CM-9 fixed (W2-8). A blank `system_override` is stripped to none at the start of `/ask`, so the permission check, the system prompt and the footer all ignore it. Test: hunt `test_a_blank_system_override_falls_back_to_the_saved_prompt`.

Tests changed (all approved or in Owns):
- `tests/pin/CM/test_ask.py`: `test_whitespace_system_override_sends_an_empty_system_prompt` renamed `..._falls_back_to_the_default` (W2-8). `test_empty_model_reply_is_shown_as_a_warning`: the reply is no longer in the history (Q1b).
- `tests/pin/CM/test_translate.py`: `test_range_mixed_cached_uncached_and_blank` and `test_range_all_cached_makes_no_api_call` now count the lines shown in `total` (CM-10). I did not touch task 34's two range tests. After the merge, range footers count a missing entry as failed (W2-3).
- `tests/pin/BT/test_client.py`: chat asserts compare to `ChatReply` (Q1).
- `tests/hunt/BT/test_hunt_client.py` (2 tests) and `tests/regress/test_bt_1_ask_failure_text.py` (1 assert): `.text` (Q1, approved).
- `tests/hunt/CM/test_probes_cm.py:56`: asserts the CM-6 refusal (approved).
- Hunt tests: six `@finding` markers removed. `test_superseded_edit_is_not_posted` also clears the edit cooldown before the second edit (D4 postdates the test, and without the clear the edit is held 5 s). The CM-7 hunt test now expects the W5 failure text.
- `tests/diff/probes_pin_bt.py`: an edit was approved, but none was needed in the end (no change).

Additions: `api/client.py`: `NoKeyAvailable`, `ChatReply` (top level, for the module map), keyword `on_sent` on `translate_batch`/`translate_single`/`_complete_translation`. `TranslateBot._waiting_request`, `TranslateBot._log_unposted_alert`, `AskConfigStore.give_back_daily_quota`. Reply text "❌ Both messages must be in the same channel." No store shape, command or prompt change, so there is no approved-changes file.

Checks: full `check` PASS (1138 passed, 1 skipped, 31 xfailed). `check-scope --label task-35`: CHANGED 2 areas, `client.py:chat` (CM-7) and `translate.py:_fetch_range` (CM-6), both in Owns.

Assumptions: BT-21 also logs when no log channel is set at all.

## Verify round 1 (four fixes)
1. Console spam: `_alert_post_failure` keeps its window claimed whether the alert was posted or written to the console. Pins in `tests/pin/BT/test_post_failure_alerts.py` changed: `test_unsent_alert_does_not_use_up_the_window` became `test_unsent_alert_uses_up_the_window`, and `test_alert_whose_send_fails_does_not_use_up_the_window` became `..._uses_up_the_window`.
2. BT-6 race: `_flush` registers a per-flush `prepared` list in the new `TranslateBot._preparing`. `_sort_batch(..., prepared)` adds each request before awaiting its context, the list is cleared once queued, and the group is dropped in `finally`. `_waiting_request` also looks there. If a flush fails, the queued requests it took out to rebuild are added to `_fail_all`, so every absorbed interaction gets the failure reply. The earlier "rare gap" is closed. Tests: `tests/regress/test_bt_6_in_flight_edit.py::test_result_arriving_while_the_newer_edit_awaits_its_context_is_not_posted` and `::test_a_queued_request_taken_out_by_a_failed_flush_is_told`. Both fail without the fix.
3. BT-7: `_complete_translation` calls `on_sent` after a success or after an `Exception` from a sent request. `NoKeyAvailable` and cancellation count nothing, and nothing runs in a `finally`. Test: `tests/regress/test_bt_7_cancelled_call_not_counted.py`.
4. CM-7: `ask_command` runs under try/finally with an `answered` flag. The call is given back unless a model answer was shown. Errors and cancellation are included. The history is stored after the answer is sent. Test: `tests/regress/test_cm_7_give_back_quota.py::test_an_error_before_the_answer_gives_the_call_back`.
Checks: full `check` PASS (1142 passed, 1 skipped, 31 xfailed). check-scope is unchanged: 2 areas, both in Owns.

## Verify round 2
- Concern 5: not a defect (orchestrator decision, in decisions.md).
- Concern 6 fixed: `/ask` charges the call and stores the turn as soon as `chat` returns a good reply, before any followup is sent. The `finally` gives the call back only when no model answer arrived (a failure, or an exception or cancellation before the reply). New test: `tests/regress/test_cm_7_give_back_quota.py::test_a_good_answer_stays_charged_and_stored_when_sending_it_fails`. Checks: `check` PASS (1143 passed, 1 skipped, 31 xfailed); check-scope still shows the same 2 areas in Owns.
