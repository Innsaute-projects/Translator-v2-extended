# Task 13 progress (bug hunt CM) — STOPPED on usage limit, resume from here
Plan: read commands/* + app.py; triage CL-CM-1..5 + split notes; tests/hunt/CM/*.py (xfail strict per confirmed
finding), tasks/findings/CM.md, tests/diff/probes_cm.py; check-scope --base 7d31947; report.

## Done (all steps; final commit "task 13: ...")
- Read every function in commands/{__init__,helpers,admin,apikey,ask,moderation,glossary,translate}.py and app.py.
- tests/hunt/CM/test_hunt_translate.py, test_hunt_moderation_glossary.py, test_hunt_ask_admin.py:
  `scripts/check.sh tests/hunt/CM` PASS (11 passed, 19 xfailed). With `--runxfail --tb=line` every xfail fails on
  its own assertion (checked: right reasons).
- tests/diff/probes_cm.py (areas suffixed [cm]); check-scope --label task-13 --base 7d31947: UNCHANGED, 137 areas.

## Next
1. Add tests/hunt/CM/test_probes_cm.py (like tests/pin/CM/test_probes_cm.py) to prove probes_cm.py runs and
   returns real answers (not RAISES everywhere) on the current layout.
2. Write tasks/findings/CM.md in the plan's Findings format from the list below (most severe first), with
   `## Seen in other areas` and `## Fake gaps`.
3. Full `scripts/check.sh` PASS, check-scope again, commit, tasks/task-13.report.md (<=30 lines), log `built`.

## Findings (ids already used in test markers; Where / test)
- BH-CM-1 security, multi-server yes: /config lets any activated server's admin change bot-wide settings
  (TARGET_LANGUAGE, OUTPUT_MODE, LOG_CHANNEL_ID, intervals...) for every server. admin.py:config_command.
  Tests: test_hunt_ask_admin.py::test_an_admin_of_one_server_cannot_change_the_language_of_another, ::..._take_the_operator_log_channel
- BH-CM-2 security: /ask channel_history reads history the invoker lacks Read Message History for (CL-CM-1). ask.py:ask_command.
  ::test_ask_channel_history_needs_read_message_history
- BH-CM-3 security: channel-history fence escape: one-pass `.replace("</channel_history>", "")` turns
  "</channel_</channel_history>history>" into a closing tag. ask.py:_channel_history_note. ::test_a_message_cannot_close_the_channel_history_fence
- BH-CM-4 crash: private-thread links -> AttributeError (Thread has no get_member) for every non-Manage-Threads user,
  /translate message and range (CL-CM-5, kickoff split note). helpers.py:_readable_channel. test_hunt_translate.py 3 tests.
- BH-CM-5 abuse/crash: glossary unbounded (term length, count; also writable in non-activated servers, original
  behaviour); /glossary list HTTP 400 past 2000 chars (permanently broken for that server); a long term is saved then
  the reply fails. glossary.py:glossary_add/glossary_list. test_hunt_moderation_glossary.py 2 tests.
- BH-CM-6 wrong-result: /translate range ignores to_message's channel (CL-CM-2). translate.py:_fetch_range. ::test_range_with_links_from_two_channels_is_refused
- BH-CM-7 wrong-result: failed /ask uses a daily-quota call and stores "⚠️ Request failed: HTTP 500" as an assistant
  turn (resent with include_history). Cause shared with api/client.py:chat returning error text (BT). ::test_a_failed_ask_is_not_charged_or_kept_in_history
- BH-CM-8 wrong-result/crash: mute duration unbounded: "0m" replies "muted" but already expired; 320-digit duration
  -> OverflowError, generic error. moderation.py:autotranslate_mute. 2 tests.
- BH-CM-9 wrong-result: whitespace system_override sends an empty system prompt (pinned as-is in tests/pin/CM/test_ask.py). ::test_a_blank_system_override_falls_back_to_the_saved_prompt
- BH-CM-10 wrong-result: /translate range never calls stats.record_translation (message/auto do). ::test_range_translations_count_in_the_server_stats
- BH-CM-11 ux: /autotranslate list cuts at 1000 chars mid-line, "…and N total" (CL-CM-4). moderation.py:_field_value.
- BH-CM-12 ux: range cooldown int() truncation -> "wait 0s" (CL-CM-3); pin test shows 44s for 44.5s. translate_range_command.
- BH-CM-13 ux: /apikey list HTTP 400 with >25 keys (field limit) or >6000 chars. apikey.py:apikey_list.
- BH-CM-14 ux, likely, no test: a channel override can never be cleared back to "follow the server" (set_channel only on/off).
- BH-CM-15 ux/privacy: /askallow remove keeps bot.ask_history[user]; user cannot /askreset; returns on re-add. ::test_askallow_remove_forgets_the_users_conversation
- BH-CM-16 ux, suspicion, no test: /translate message|range ignore WATCHED_CHANNEL_IDS; the menu (and reactions) enforce it.
- BH-CM-17 abuse, suspicion, no test: /translate text|message have no per-user cooldown (range has 60 s); any member drives direct API calls.

## Seen in other areas (for CM.md)
- BT/ST: glossary add/remove and /config bump one global bot.revision -> every server's cache invalidated (multi-server, perf).
- BT: api/client.py:chat returns warning strings instead of raising (root of BH-CM-7).
- TX: text.py:_parse_duration accepts any digit count / zero (root of BH-CM-8); huge glossary drives _prompt_budget to its 200 floor.
- ST: MuteStore.unmute returns True for an expired-but-stored mute -> "✅ unmuted" for someone not muted.
## Fake gaps
- FakeGuild.fetch_channel for another server's channel raises NotFound; real discord.py raises InvalidData (ClientException). Both are caught.

Open questions: none. Last check: full check PASS (740 passed, 1 skipped, 19 xfailed); check-scope --base 7d31947 UNCHANGED. Status: built.
