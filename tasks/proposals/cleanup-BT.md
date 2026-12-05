# Cleanup proposals: BT (bot/*, api/client.py), task 8

No `delete-unused` entries: `scripts/find-unused.sh` over the whole package lists nothing in `bot/*` or
`api/client.py`; the candidates it shows for these files alone (`keys_changed`, `chat`, `bump_revision`,
`ask_config`, `ask_history`, `password_cooldowns`, `range_cooldowns`, `range_queue_size`, `failures`,
`finished_at`) all have callers in `commands/*` or `api/keys.py` (`grep -rn` confirmed).
Line references are to the cleaned-up code (task 8 commits). `suspected-bug` entries go to the BT bug hunt, not cleanup.

## CL-BT-1: Missing dedicated channel silences public translations in every server
Kind:       suspected-bug
Where:      translatebot/bot/core.py:TranslateBot._output_channel (from _post_translations)
Evidence:   With OUTPUT_MODE=dedicated_channel and TRANSLATIONS_CHANNEL_ID unreachable, `_output_channel` returns None
            for every message, so servers other than the dedicated channel's also lose their public posts. The
            docstring says other servers post in their source channel. Pinned by
            tests/pin/BT/test_core.py::test_dedicated_channel_missing_posts_nothing_and_alerts. Multi-server: yes.
Change:     (for the hunt/wave) when `dedicated` is None, fall back to the source channel (or only drop posts for the
            server that configured the dedicated channel).
Risk:       Servers that expect "dedicated or nothing" would start seeing posts in their channels.
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-2: The embed can exceed Discord's 6000-character total, and then nothing is posted
Kind:       suspected-bug
Where:      translatebot/bot/embeds.py:translation_embed
Evidence:   Each part is truncated separately (description 4096, Original/Note/Answer 1024 each), up to about
            7200 characters in total, more than Discord's 6000-per-embed limit. A long translation (a Nitro message of up to 4000
            characters) with a note gets HTTP 400: auto-translations are only logged, and interactions get no answer.
            Read, not run.
Change:     (for the hunt) cap the description by what the other parts leave of 6000.
Risk:       Long translations would be cut shorter than now.
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-3: /ask error replies show the raw exception text
Kind:       suspected-bug
Where:      translatebot/api/client.py:TranslationAPIClient.chat
Evidence:   `return f"⚠️ Request failed: {exc}"`. The exception comes from the last key tried. For connection errors,
            aiohttp's message names the API host and port (e.g. "Cannot connect to host api.x:443 ssl:..."), so the user
            sees the endpoint. Pinned text: test_client.py::test_chat_errors ("⚠️ Request failed: HTTP 500").
Change:     (for the hunt) reply with a fixed message and log the details.
Risk:       Less detail for the owner when /ask fails (still in the log).
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-4: Editing a translated message leaves the old translation up
Kind:       behaviour-change
Where:      translatebot/bot/core.py:TranslateBot.on_message_edit, _deliver
Evidence:   A re-translation posts a second embed (✏️) and the first one stays. If the edit makes the message
            English (no foreign language detected), the outdated translation stays with nothing to correct it. Pinned by
            test_core.py::test_edit_of_a_translated_message_posts_a_new_marked_translation and test_edits_that_do_not_retranslate.
Change:     edit the earlier post in place (it is in `_posts`), or delete it when the edit is no longer foreign.
Risk:       Message.edit is a new Discord call (permissions, rate limits); the fakes do not model bot edits yet.
Status:     rejected (decisions.md:21): edited messages keep their old translation posts on purpose

## CL-BT-5: Every failing post sends one log-channel alert per message
Kind:       behaviour-change
Where:      translatebot/bot/core.py:TranslateBot._dedicated_channel, TranslateBot._send_public
Evidence:   Each `_post_translations` call with a missing dedicated channel, and each Forbidden send, calls
            notify_log_channel. A busy channel without send permission alerts once per message. Pinned by
            test_send_forbidden_alerts_log_channel_and_is_not_remembered.
Change:     alert at most once per channel per N minutes (in-process cooldown, time.monotonic()).
Risk:       A second, different failure in the same window would not be reported.
Status:     approved (decisions.md:20); applied (POST_FAILURE_ALERT_INTERVAL = 600 s in bot/core.py)

## CL-BT-6: A failure in _flush can say "something went wrong" about messages that are still queued
Kind:       suspected-bug
Where:      translatebot/bot/core.py:TranslateBot._flush
Evidence:   The queue is extended before `_notify_deleted` and the cached `_post_translations` run. If one of those
            raises, `_fail_all(batch.messages)` tells every requester the translation failed, and then the queued
            ones are translated and answered anyway. A `gather_context` error on one message also fails the whole
            batch (pinned: test_flush_crash_fails_everyone). Read, not run (the first case).
Change:     (for the hunt) fail only the entries not yet handed on; gather context per message with its own fallback.
Risk:       Low.
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-7: api_calls counts calls that never reached the API
Kind:       suspected-bug
Where:      translatebot/bot/core.py:TranslateBot.translate_message, TranslateBot._translate_queued
Evidence:   `record_api_call` runs whatever the outcome, including "no API key available", where no request
            was sent. Pinned: test_translate_message_failure_is_not_cached_but_counted. /stats shows the number.
Change:     count only when a request went out (key.calls changed), or rename the stat to "attempts".
Risk:       /stats numbers would drop compared with history.
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-8: Reactions translate messages from IGNORED_USER_IDS
Kind:       suspected-bug
Where:      translatebot/bot/core.py:TranslateBot._translate_reacted_message
Evidence:   Auto-translation skips `IGNORED_USER_IDS` (`_auto_translate_applies`). The reaction path only skips bot
            authors. Mute and /notme are deliberately auto-only (their descriptions say "auto-translation"), but
            IGNORED_USER_IDS has no such wording. Read, not run.
Change:     (for the hunt, if ignoring is meant to be total) also skip IGNORED_USER_IDS authors on reactions.
Risk:       Low.
Status:     to the BT bug hunt (decisions.md:22)

## CL-BT-9: Name the literal tuning values of the API client
Kind:       contract (new config names) / cross-area (config.py belongs to TX)
Where:      translatebot/api/client.py:TranslationAPIClient._post (timeout 90), _complete_translation (temperature 0.2),
            chat (temperature 0.7, history budget floor 500); translatebot/bot/core.py:_import_env_api_key ("glm-5.2:free")
Evidence:   The other intervals, cooldowns and limits live in config.py or api/parsing.py; these are literals in code.
Change:     add API_TIMEOUT_SECONDS, TRANSLATION_TEMPERATURE, ASK_TEMPERATURE, MIN_ASK_HISTORY_CHARS and DEFAULT_MODEL
            to config.py (module map updated), and use them here. Values unchanged.
Risk:       Module-map change only. No behaviour change.
Status:     approved (decisions.md:20), applied by orchestrator
