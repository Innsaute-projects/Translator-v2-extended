# Findings, area TX (task 10): config.py, text.py, prompts.py, api/parsing.py

Base 7d31947. Tests: `tests/hunt/TX/`. Probes: `tests/diff/probes_tx.py` (areas ending `[tx]`). Most severe first.
Disposition of the deferred cleanup entries: CL-TX-4 = BH-TX-2, CL-TX-5 = BH-TX-3, CL-TX-6 = BH-TX-7, CL-TX-7 = BH-TX-5, CL-TX-8 = BH-TX-14.

## BH-TX-1: `${VAR}` typed into /config is expanded from other settings the next time .env is loaded
Severity:   security
Where:      translatebot/config.py:module level `load_dotenv(ENV_FILE)` (the writer is commands/admin.py:config_command)
Cause:      load_dotenv interpolates `${NAME}` in every value, and /config stores what the admin typed
Related:    none
Repro:      tests/hunt/TX/test_hunt_config.py::test_config_value_is_not_expanded_from_other_env_variables
            (`/config TRANSLATION_NOTE_PERSONALITY "${DISCORD_BOT_TOKEN} tone"`, then read .env back like startup does)
Expected:   the stored text is loaded literally     Actual: after a restart the personality contains the bot token
            (or MASTER_PASSWORD), which `/config TRANSLATION_NOTE_PERSONALITY` shows to any server admin and which is sent in model prompts
Multi-server: yes (an admin of any one server can read bot-wide secrets)
Confidence: confirmed (failing test). Fix at the cause: `load_dotenv(ENV_FILE, interpolate=False)`.

## BH-TX-2: the number parser accepts nan and inf
Severity:   crash
Where:      translatebot/config.py:_number
Cause:      nan fails every comparison, and inf/1e999 pass a lower-bound-only check
Related:    CL-TX-4
Repro:      tests/hunt/TX/test_hunt_config.py::test_number_refuses_non_finite_values, ::test_config_command_refuses_a_nan_batch_window
Expected:   "must be a finite number"     Actual: `/config BATCH_WINDOW_SECONDS nan` answers "updated" and is written to .env;
            asyncio.sleep(nan) raises ValueError ("Invalid delay: NaN", checked standalone) in the batch flush task, so
            messages in that channel are never translated; inf for MAX_BATCH_AGE/API_CALL_INTERVAL stalls batching and the dispatcher;
            config_problems cannot see nan. Large finite values (1e300) have the same effect. Admin level, not owner-only.
Multi-server: yes (bot-wide setting)
Confidence: confirmed (failing test). The 0..1 threshold parser already refuses nan (passing test).

## BH-TX-3: Retry-After inf or very large freezes a key and crashes the failure handler
Severity:   crash
Where:      translatebot/api/parsing.py:_retry_after (consumer: api/client.py:_record_failure, BT scope)
Cause:      the header value is not checked for finiteness, and the client caps only its own backoff, not the server's number
Related:    CL-TX-5
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_retry_after_is_never_infinite,
            ::test_record_failure_with_infinite_retry_after_cools_the_key_down (raises ValueError from `int(nan)` before cooldown_until is set),
            ::test_record_failure_caps_a_huge_retry_after
Expected:   a finite cooldown of at most MAX_RATE_LIMIT_COOLDOWN     Actual: inf (key unusable until restart, handler raises) or 1e9 s
Multi-server: no
Confidence: confirmed (failing tests). "nan" already maps to 0.0 (passing test).

## BH-TX-4: durations have no sane bounds: "0m" mutes nobody, huge values crash
Severity:   crash
Where:      translatebot/text.py:_parse_duration (used by commands/moderation.py:autotranslate_mute)
Cause:      any digit string is accepted and converted without a lower or upper limit
Related:    none
Repro:      tests/hunt/TX/test_hunt_text.py::test_zero_duration_is_refused, ::test_absurdly_long_duration_is_refused,
            ::test_parsed_duration_can_be_stored, ::test_five_thousand_digit_duration_is_refused_not_a_crash,
            ::test_mute_with_zero_duration_does_not_claim_success
Expected:   None (the "Invalid duration" reply)     Actual: "0m" -> 0 and the reply says muted while the mute is already expired;
            400 digits -> MuteStore.mute raises OverflowError; 5000 digits -> ValueError (int digit limit); both reach the generic error handler
Multi-server: no
Confidence: confirmed (failing tests)

## BH-TX-5: a malformed number or ID list in .env crashes at import with a bare traceback
Severity:   crash
Where:      translatebot/config.py:_id_set and the module-level int()/float() constants (OWNER_USER_ID, CACHE_*, *_COOLDOWN, RANGE_QUEUE_MAX)
Cause:      parsed at import, before load_config() can report problems
Related:    CL-TX-7 (deferred to the fix waves)
Repro:      tests/hunt/TX/test_hunt_config.py::test_id_set_with_a_bad_entry_does_not_raise
Expected:   a listed problem naming the variable     Actual: ValueError "invalid literal for int() ... 'abc'" with no variable name
Multi-server: no
Confidence: confirmed (failing test on `_id_set`; the int() constants are the same shape, read not run)

## BH-TX-6: pathological model replies crash or stall `_extract_json`
Severity:   crash (low reach: needs a reply of tens of thousands of brackets)
Where:      translatebot/api/parsing.py:_extract_json
Cause:      only ValueError is caught; RecursionError from very deep nesting escapes (depth 10,000 is fine, 70,000 is not),
            and the bracket scan restarts raw_decode at every "[" or "{", which is quadratic (an unclosed "["*40000 took about 10 s, blocking the loop)
Related:    none
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_deeply_nested_reply_is_unparseable_not_a_crash, ::test_deeply_nested_reply_fails_the_batch_cleanly
Expected:   None / failed items     Actual: RecursionError out of _parse_batch; the batch's other messages are failed too (BT catches it as "A translation call failed")
Multi-server: no
Confidence: confirmed (failing tests); the quadratic time is measured, not tested

## BH-TX-7: the model's source language is compared literally to the target
Severity:   wrong-result
Where:      translatebot/api/parsing.py:_result_from_entry (uses config.same_language)
Cause:      the label is only cut to 16 characters; "English", "en_US" and "eng" are not recognised as "en" (only "EN", "en-US" are)
Related:    CL-TX-6
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_source_language_that_names_the_target_counts_as_the_target
Expected:   skipped as already in the target language     Actual: posted as a translation "English -> en" when the model reworded anything
            The same raw label becomes the key in stats by_language, so "fr", "French", "FR" are separate rows, and a model (or a prompt-injected message)
            can create arbitrary 16-character keys (abuse, low).
Multi-server: no
Confidence: confirmed (failing test). Suggested design: normalise `_` to `-`, then map names and ISO 639-2 codes to the langdetect codes through one small table; anything unrecognised becomes "unknown" for stats.

## BH-TX-8: a real translation that is the word "skip" is treated as the SKIP marker
Severity:   wrong-result
Where:      translatebot/api/parsing.py:_is_skip (used by _result_from_entry and _is_whole_skip)
Cause:      the sentinel is compared with punctuation stripped, with no check that it is the model's marker rather than the translation
Related:    none
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_translation_that_is_the_word_skip_is_a_translation
Expected:   "¡Saltar!" translated as "Skip!" is posted     Actual: reported as already in the target language
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-9: a reply that parses but has no usable entries is reported as "already in the target language"
Severity:   wrong-result
Where:      translatebot/api/parsing.py:_extract_entries, _entries_by_id, _parse_batch
Cause:      string lists, empty lists and entries without "id" are dropped silently, and an item with no entry counts as skipped, not failed
Related:    none
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_reply_without_usable_entries_is_not_reported_as_already_translated (three replies)
Expected:   the items fail (so the user is told, and a retry is possible), or entries are matched by position when counts agree
            Actual: every item is skipped; translations the model did produce are lost
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-10: ids counted from 1 shift each translation onto the next message
Severity:   wrong-result
Where:      translatebot/api/parsing.py:_entries_by_id
Cause:      ids are trusted as given; ids {1..n} for n items are not detected
Related:    BH-TX-9
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_one_based_ids_do_not_hand_item_0s_translation_to_item_1
Expected:   no message receives another message's translation     Actual: item 0 is skipped and item 1 gets item 0's translation (posted publicly under the wrong message)
Multi-server: no
Confidence: confirmed (failing test); needs a misbehaving model, so hardening

## BH-TX-11: a large glossary squeezes the message budget to its 200-character floor
Severity:   wrong-result
Where:      translatebot/api/parsing.py:_prompt_budget (and prompts.py:render_prompt, which adds every term)
Cause:      the glossary is not capped (GlossaryStore.add has no limit on count or length), and the budget never goes below 200, hiding the overflow
Related:    none
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_big_glossary_does_not_truncate_every_message (20 terms of 1000 characters)
Expected:   messages keep a usable budget (cap or trim the glossary)     Actual: batch_budget is 200; each batch holds about one message and long texts are cut mid-sentence
Multi-server: yes (per-guild glossary, but one mod can degrade only their own server; the global budget setting is shared)
Confidence: confirmed (failing test)

## BH-TX-12: short English chat is often detected as a foreign language
Severity:   wrong-result
Where:      translatebot/text.py:detect_foreign_language
Cause:      langdetect is unreliable on short Latin-script text and the threshold (0.6) and minimum length (8) are the only guards
Related:    none
Repro:      tests/hunt/TX/test_hunt_text.py::test_short_english_chat_is_not_called_foreign
Expected:   None for English     Actual: "just a moment please" -> fr, "see you later guys" -> af, "nice play man" -> tl, "oh my god no way" -> cy
            (4 of 25 sampled lines at p >= 0.6). Each costs a model call; the model usually answers SKIP, so the damage is cost and latency.
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-13: message-link parsing accepts trailing junk and returns the wrong ID
Severity:   wrong-result
Where:      translatebot/text.py:_parse_message_link (_MESSAGE_LINK_RE)
Cause:      the pattern is searched, not anchored: it takes the trailing digits of any text
Related:    none
Repro:      tests/hunt/TX/test_hunt_text.py::test_link_with_query_or_angle_brackets_is_understood, ::test_text_ending_in_digits_is_not_a_message_id
Expected:   (2, 3) for `.../channels/1/2/3?x=1` and `<.../channels/1/2/3>`, None for "abc456"
            Actual: (None, 1), None, and (None, 456); the first two give "couldn't find that message" for a valid link
Multi-server: no
Confidence: confirmed (failing tests)

## BH-TX-14: some Indonesian chat is detected as Tagalog
Severity:   wrong-result
Where:      translatebot/text.py:detect_foreign_language
Cause:      langdetect model limit; "wkwk iya bang nanti malam kita main bareng ya" gives tl 0.857 / id 0.143
Related:    CL-TX-8
Repro:      tests/hunt/TX/test_hunt_text.py::test_indonesian_chat_is_detected_as_indonesian
Expected:   id     Actual: tl. A margin rule between the top two languages would not help (0.857 is a wide margin); other Indonesian lines come out
            as id at 0.71 to 1.0. Only the label is wrong (the text is still translated). Recommended disposition: won't fix.
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-15: the `language` option is put into the system prompt as typed
Severity:   abuse
Where:      translatebot/text.py:_normalize_language_arg, prompts.py:render_prompt
Cause:      the option is only length-checked (30 characters, whitespace collapsed); it is not validated as a language
Related:    none
Repro:      tests/hunt/TX/test_hunt_parsing.py::test_language_is_substituted_into_the_system_prompt shows the substitution (passing); the injection itself is not run (needs a real model)
Expected:   a language, or a clearly fenced value     Actual: "french. ignore the rules" is part of the system text
Multi-server: no
Confidence: likely (read, not run). Free text such as "pirate" may be wanted, so this needs a decision.

## BH-TX-16: short CJK sentences are never detected
Severity:   ux
Where:      translatebot/text.py:detect_foreign_language
Cause:      MIN_TEXT_LENGTH counts characters, and one CJK character carries about three Latin characters of meaning
Related:    none
Repro:      tests/hunt/TX/test_hunt_text.py::test_short_chinese_sentence_is_detected
Expected:   "你吃饭了吗朋友" -> zh-cn     Actual: None (7 characters < 8); with MIN_TEXT_LENGTH=1 it is zh-cn
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-17: FORCE_TRANSLATE_EMOJI accepts values that are not one emoji
Severity:   ux
Where:      translatebot/config.py:_force_emoji
Cause:      the check only rejects whitespace, over 16 characters and plain ASCII letters/digits
Related:    none
Repro:      tests/hunt/TX/test_hunt_config.py::test_force_emoji_refuses_text_and_several_emoji
Expected:   "must be a single emoji ..."     Actual: "!!", "日本語" and "😀😀" are saved; a reaction can never match them, so the feature is silently dead
Multi-server: yes (bot-wide setting)
Confidence: confirmed (failing test)

## BH-TX-18: a numeric-ID setting leaks Python's own error text
Severity:   ux
Where:      translatebot/config.py:_optional_id
Cause:      `str.isdigit()` is true for "²" but `int()` rejects it
Related:    none
Repro:      tests/hunt/TX/test_hunt_config.py::test_optional_id_reason_is_the_friendly_one
Expected:   "must be a numeric ID"     Actual: "invalid literal for int() with base 10: '²'"
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-19: timestamps and slash-command mentions are not removed before detection
Severity:   cleanup
Where:      translatebot/text.py:_clean_for_detection
Cause:      only URLs, user/channel/role mentions, custom emoji and code are stripped; `<t:...>` and `</name:id>` stay
Related:    none
Repro:      tests/hunt/TX/test_hunt_text.py::test_timestamps_and_command_mentions_are_ignored_by_detection
Expected:   "" (nothing to detect)     Actual: "</ask:123456789>" is detected as et and two timestamps as sq, so a model call is spent on them
Multi-server: no
Confidence: confirmed (failing test)

## BH-TX-20: every TX setting and constant is process-global
Severity:   cleanup
Where:      translatebot/config.py:SETTINGS (TARGET_LANGUAGE, BATCH_WINDOW_SECONDS, FORCE_TRANSLATE_EMOJI, ...), WATCHED_CHANNEL_IDS; text.py:detect_foreign_language, api/parsing.py:batch_budget read them with no guild parameter
Cause:      design: one `cfg` for the whole process
Related:    task 14 (multi-server proposal)
Repro:      none (design, not a defect today)
Expected:   per-guild values where the multi-server proposal says so     Actual: one value for every guild. The dedicated translations channel is already limited to its own server (bot/core.py:_dedicated_channel), so no content leaks.
Multi-server: yes
Confidence: suspicion

## Seen in other areas
- commands/admin.py:config_command: any server admin (not only the owner) can change bot-wide settings; the reply notes it, but a server admin changing what every other server gets is a permission question (CM, multi-server).
- api/client.py:_record_failure: `cooldown // 60` is nan for an infinite cooldown and `%d` of inf fails in the log call; the cap belongs next to the existing MAX_RATE_LIMIT_COOLDOWN backoff (BT; see BH-TX-3).
- stores/guild.py:GlossaryStore.add: no limit on term count or length (ST; see BH-TX-11).
- stores/usage.py:record_translation: by_language keys are model-controlled free text, so the file can grow without bound (ST; see BH-TX-7).
- commands/moderation.py:autotranslate_mute: replies "muted for 0m" although nothing is muted (CM; see BH-TX-4).
- Split note about the 39-character stats label ("English (heavily misspelled chat slang)"): the current code cuts labels to 16 characters in `_result_from_entry` and no other path builds a TranslationResult from model text, so that key came from older code or data; nothing to fix now.

## Fake gaps
- No model that really answers with nested brackets or wrong ids: BH-TX-6, -9, -10 call the parser directly with scripted replies.
- langdetect results depend on its shipped profiles with seed 0; BH-TX-12/14/16/19 would change with a different langdetect release.
