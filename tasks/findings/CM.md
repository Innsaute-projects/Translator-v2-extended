# Findings: CM (commands/*, app.py), task 13

Scope read: every function in `translatebot/commands/{__init__,helpers,admin,apikey,ask,moderation,glossary,translate}.py`
and `translatebot/app.py`, after the menu rework (decisions.md 23–32). Inputs: CL-CM-1..5 (all suspected bugs, all
confirmed below) and the split notes. The split note on `/password` (a right password inside the cooldown after a
wrong one is refused) is intended and commented in the code, so it is not a finding. `app.py:main` has no finding.
Tests: `tests/hunt/CM/`; probes: `tests/diff/probes_cm.py` (areas `[cm]`).

## BH-CM-1: any activated server's admin changes bot-wide settings for every server through /config
Severity:   security
Where:      translatebot/commands/admin.py:config_command
Cause:      settings are one process-global `cfg`, and every setting that is not `owner_only` is open to any server admin
Related:    task 14 (multi-server spike); seen-in-other-areas note on the global revision
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_an_admin_of_one_server_cannot_change_the_language_of_another, ::test_an_admin_of_one_server_cannot_take_the_operator_log_channel
Expected:   a server admin's change affects only their server (or is owner-only)     Actual: Beta's admin sets TARGET_LANGUAGE=ja for Alpha too, and can point LOG_CHANNEL_ID (the owner's alerts about all servers, key names included) at a Beta channel
Multi-server: yes
Confidence: confirmed (failing test)

## BH-CM-2: /ask channel_history shares history the invoking user may not read
Severity:   security
Where:      translatebot/commands/ask.py:ask_command
Cause:      `gather_channel_history(interaction.channel, ...)` reads with the bot's permissions; the user's Read Message History is never checked (CL-CM-1)
Related:    CL-CM-1
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_ask_channel_history_needs_read_message_history
Expected:   history is only read when `_can_read(interaction.permissions)`, else an ephemeral ❌     Actual: the history goes to the model (and with public=True its summary is posted)
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-3: a chat message can close the /ask channel-history fence and pose as instructions
Severity:   security
Where:      translatebot/commands/ask.py:_channel_history_note
Cause:      a one-pass `.replace("</channel_history>", "")` turns `</channel_</channel_history>history>` into a closing tag
Related:    none
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_a_message_cannot_close_the_channel_history_fence
Expected:   exactly one `</channel_history>` in the system prompt     Actual: two; the text after the planted tag sits outside the fence
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-4: links into a private thread crash /translate message and /translate range
Severity:   crash
Where:      translatebot/commands/helpers.py:_readable_channel
Cause:      `channel.get_member(user.id)` on a private thread; discord.py 2.7.1 `Thread` has no `get_member` (CL-CM-5)
Related:    CL-CM-5; kickoff split note; pinned as-is in tests/pin/CM/test_helpers.py (the two `..._with_attribute_error` tests must change with the fix)
Repro:      tests/hunt/CM/test_hunt_translate.py::test_a_private_thread_member_can_translate_a_message_linked_from_the_thread, ::test_a_non_member_gets_the_no_access_reply_for_a_private_thread_link, ::test_a_range_in_a_private_thread_does_not_crash
Expected:   members get the translation, non-members the no-access reply     Actual: AttributeError, generic "Something went wrong" for everyone without Manage Threads
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-5: the glossary has no size limit; past 2,000 characters /glossary list stops working
Severity:   abuse
Where:      translatebot/commands/glossary.py:glossary_add (and glossary_list)
Cause:      no cap on term length or count; the list and the add reply are sent as one message without a length check
Related:    seen-in-other-areas note on the prompt budget
Repro:      tests/hunt/CM/test_hunt_moderation_glossary.py::test_glossary_list_still_answers_after_many_terms, ::test_glossary_add_of_a_long_term_is_refused_not_saved_behind_an_error
Expected:   long terms and oversize glossaries refused; the list always answers     Actual: HTTP 400 and the generic error for /glossary list from then on; a 3,000-char term is saved while the mod sees an error. /glossary add also works in servers never activated (original behaviour), so anyone who invites the bot can grow glossary.json
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-6: /translate range ignores the channel of to_message
Severity:   wrong-result
Where:      translatebot/commands/translate.py:_fetch_range
Cause:      only `start[0]` is resolved; `end[0]` is never compared (CL-CM-2)
Related:    CL-CM-2
Repro:      tests/hunt/CM/test_hunt_translate.py::test_range_with_links_from_two_channels_is_refused
Expected:   "❌ Both messages must be in the same channel." and no model call     Actual: a slice of the first link's channel is translated
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-7: a failed /ask uses a daily call and is stored as the model's answer
Severity:   wrong-result
Where:      translatebot/commands/ask.py:ask_command
Cause:      quota is charged before the call, and `bot.api.chat` returns "⚠️ Request failed: …" as text, which is appended to the history like a reply
Related:    seen-in-other-areas note on api/client.py:chat
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_a_failed_ask_is_not_charged_or_kept_in_history
Expected:   no quota used, history unchanged     Actual: one call charged; the warning is resent to the model as an assistant turn with include_history
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-8: /autotranslate mute accepts a zero or a huge duration
Severity:   wrong-result
Where:      translatebot/commands/moderation.py:autotranslate_mute
Cause:      the parsed duration is never bounded (`_parse_duration` takes any digit count, zero included)
Related:    seen-in-other-areas note on text.py:_parse_duration
Repro:      tests/hunt/CM/test_hunt_moderation_glossary.py::test_a_zero_mute_duration_is_refused, ::test_a_huge_mute_duration_gets_a_clear_answer
Expected:   "0m" refused; an over-long duration refused or capped     Actual: "muted for 0m" with an already expired mute; a 320-digit duration raises OverflowError (generic error)
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-9: a blank system_override sends an empty system prompt
Severity:   wrong-result
Where:      translatebot/commands/ask.py:ask_command
Cause:      `(system_override or saved or DEFAULT).strip()`: "   " is truthy, so it wins and strips to ""
Related:    pinned as-is in tests/pin/CM/test_ask.py::test_whitespace_system_override_sends_an_empty_system_prompt (changes with the fix)
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_a_blank_system_override_falls_back_to_the_saved_prompt
Expected:   the saved prompt (or the default) is used     Actual: system prompt ""
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-10: /translate range translations are missing from /stats
Severity:   wrong-result
Where:      translatebot/commands/translate.py:_translate_range_messages
Cause:      the range path records API calls and cache hits but never `stats.record_translation` (/translate message and auto-translation do)
Related:    none
Repro:      tests/hunt/CM/test_hunt_translate.py::test_range_translations_count_in_the_server_stats
Expected:   "Total translated" grows by the messages translated     Actual: unchanged
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-11: /autotranslate list cuts long lists mid-line and says "…and N total"
Severity:   ux
Where:      translatebot/commands/moderation.py:_field_value
Cause:      `listing[:1000]` slices the joined text, and the suffix counts all lines, not the hidden ones (CL-CM-4)
Related:    CL-CM-4
Repro:      tests/hunt/CM/test_hunt_moderation_glossary.py::test_autotranslate_list_cuts_at_a_line_and_counts_the_rest
Expected:   whole lines, then "…and N more"     Actual: a half line ("… (indefinite"), then "…and 62 total"
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-12: the /translate range cooldown reply rounds down ("wait 0s")
Severity:   ux
Where:      translatebot/commands/translate.py:translate_range_command
Cause:      `int(...)` truncates the remaining seconds (CL-CM-3); 44.5 s shows as 44s (pinned in tests/pin/CM/test_translate.py)
Related:    CL-CM-3
Repro:      tests/hunt/CM/test_hunt_translate.py::test_range_cooldown_never_says_wait_0s
Expected:   "wait 1s" with 0.4 s left (math.ceil)     Actual: "wait 0s"
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-13: /apikey list fails with more than 25 keys
Severity:   ux
Where:      translatebot/commands/apikey.py:apikey_list
Cause:      one embed field per key; Discord allows 25 fields and 6,000 characters per embed
Related:    none
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_apikey_list_answers_with_more_than_25_keys
Expected:   the list answers (several embeds)     Actual: HTTP 400, generic error (also about 16 keys with 200-char last errors)
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-14: a channel override can never be cleared back to "follow the server"
Severity:   ux
Where:      translatebot/commands/moderation.py:autotranslate_channel
Cause:      only on/off can be stored per channel; no option or subcommand removes an override (AutoTranslateStore has no remover)
Related:    none
Repro:      /autotranslate channel enabled:off in #a; /autotranslate server enabled:off then on: #a stays off, and /autotranslate list shows it forever (deleted channels too)
Expected:   a way to drop an override     Actual: none
Multi-server: no
Confidence: likely (read, not run)

## BH-CM-15: /askallow remove keeps the user's /ask conversation
Severity:   ux
Where:      translatebot/commands/ask.py:askallow_command
Cause:      removal clears the store entries but not `bot.ask_history[user]`; /askreset needs access the user no longer has
Related:    none
Repro:      tests/hunt/CM/test_hunt_ask_admin.py::test_askallow_remove_forgets_the_users_conversation
Expected:   history dropped on removal     Actual: kept in memory; returns if the user is allowed again
Multi-server: no
Confidence: confirmed (failing test)

## BH-CM-16: /translate message and range ignore WATCHED_CHANNEL_IDS
Severity:   ux
Where:      translatebot/commands/translate.py:_run_translate, _fetch_range
Cause:      only the Translate menu (and the reaction path) call `_channel_is_watched`; original behaviour
Related:    none
Repro:      WATCHED_CHANNEL_IDS={3001}; the menu in #3000 says "isn't one I'm configured to watch", /translate message with a #3000 link translates
Expected:   one rule for all on-demand paths (needs a decision)     Actual: menu refuses, slash commands translate
Multi-server: no
Confidence: suspicion

## BH-CM-17: /translate text and message have no per-user rate limit
Severity:   abuse
Where:      translatebot/commands/translate.py:_run_translate
Cause:      each call is a direct model call (no batching); only range has a cooldown
Related:    none
Repro:      any member of an activated server repeats /translate text; every call reaches the model
Expected:   a per-user cooldown like range's (needs a decision)     Actual: unlimited paid calls
Multi-server: no
Confidence: suspicion

## Seen in other areas
- BT/ST bot/core.py:TranslateBot.bump_revision: /glossary add|remove and /config in one server bump the single global revision, so every server's cached translations are dropped (multi-server, perf).
- BT api/client.py:TranslationAPIClient.chat: returns "⚠️ Request failed/timed out" text instead of raising, so callers cannot tell failure from an answer (root of BH-CM-7).
- TX text.py:_parse_duration: accepts zero and any number of digits (root of BH-CM-8).
- TX api/parsing.py:_prompt_budget: a large glossary (BH-CM-5) pushes the budget to its 200-character floor, so translations and ranges shrink to almost nothing.
- ST stores/guild.py:MuteStore.unmute: returns True for an expired mute still on disk, so /autotranslate unmute says "✅ unmuted" for someone who was not muted.

## Fake gaps
- FakeGuild.fetch_channel for another server's channel raises NotFound; real discord.py raises InvalidData (a ClientException). `_readable_channel` catches both, so cross-server links are refused either way.
