# Cleanup proposals, area TX (task 6): config.py, text.py, prompts.py, api/parsing.py

Nothing below is applied. Each needs the user's explicit approval (silence does not approve). The pin tests named
in each entry already describe today's behaviour; an approved change updates them in the same commit.

## CL-TX-1: Delete the unused setting parser `_text`
Kind:       delete-unused
Where:      translatebot/config.py:_text
Evidence:   `scripts/find-unused.sh` -> `translatebot/config.py:89: unused function '_text' (60% confidence)`.
            `grep -rwn "_text" translatebot --include=*.py` finds only the definition (the similar names `_context_text`
            and `.read_text` are different identifiers). No `Setting(...)` row uses it, and the original main.py
            never referenced it either (split-notes-kickoff.md).
Change:     Delete the function (14 lines) and its entry `"_text"` in the `translatebot/config.py` list of
            tests/seams/module_map.json (a module-map name, so this is also a contract edit).
Risk:       None at runtime. Anyone planning a free-text setting would write a parser again.
Status:     approved (decisions.md:20), applied in commit 24e4651

## CL-TX-2: Move the API cooldown constants and `_log_request_failure` out of api/parsing.py
Kind:       contract (move module-map names) + cross-area
Where:      translatebot/api/parsing.py: `ITEM_OVERHEAD_CHARS`, `DEFAULT_KEY_INTERVAL`, `ERROR_COOLDOWN`,
            `RATE_LIMIT_COOLDOWN`, `MAX_RATE_LIMIT_COOLDOWN`, `MAX_COOLDOWN_WAIT`, `_log_request_failure`
Evidence:   `grep -rn` shows the five key/cooldown constants are used only by api/client.py (cooldowns),
            api/keys.py and commands/apikey.py (`DEFAULT_KEY_INTERVAL`); `ITEM_OVERHEAD_CHARS` by parsing.py itself and
            commands/translate.py; `_log_request_failure` only by api/client.py (3 calls). None is about parsing a
            model reply. CLAUDE.md says constants live in config.py.
Change:     Move the constants to translatebot/config.py (beside the other fixed limits) and `_log_request_failure`
            to translatebot/api/client.py; update the importers (api/client.py, api/keys.py, commands/apikey.py,
            commands/translate.py) and tests/seams/module_map.json. Values and messages stay identical.
Risk:       Touches files owned by tasks 7, 8 and 9 (so it must be applied by the orchestrator, or those tasks, in
            the same batch) and the module map. Hunt tests that import these names from api.parsing would need the
            new path. No behaviour change.
Status:     approved (decisions.md:20), applied by orchestrator after the merge (cross-area; no code changed in task 6)

## CL-TX-3: `_flag` silently turns a typo into "off"
Kind:       behaviour-change
Where:      translatebot/config.py:_flag (used only by the ENABLE_REASONING setting)
Evidence:   `_flag("ture")`, `_flag("enabled")` and `_flag("")` all return False; pinned in
            tests/pin/TX/test_pin_config.py::test_flag. `/config ENABLE_REASONING ture` answers
            "updated to False", persists the typo to .env, and reasoning is off with no error. Every other parser in the
            table rejects unrecognised input with a reason.
Change:     Accept 1/true/yes/on and 0/false/no/off (case-insensitive); anything else raises
            `ValueError("must be 'true' or 'false'")`. Open question for the user: should a blank .env value still
            mean the default (blank_means_default already covers it for startup) and should `/config` accept
            blank? Proposed: blank is rejected by the parser, startup still falls back to the default.
Risk:       An existing .env with an unusual spelling ("y", "enabled") that currently reads as off would fail
            startup with a clear error instead. `SETTINGS/ENABLE_REASONING` differential probe changes for those inputs.
Status:     approved (decisions.md:20), applied in the commit after 24e4651

## CL-TX-4: `_number` accepts `nan` (and `inf` where only a lower bound is checked)
Kind:       suspected-bug (behaviour-change)
Where:      translatebot/config.py:_number
Evidence:   `nan` fails every comparison, so `positive and value <= 0` and `value < minimum` never fire:
            `_number(float, positive=True)("nan")` and `_number(float, 0)("nan")` return nan (pinned in
            test_number_nan_and_inf). That applies to BATCH_WINDOW_SECONDS, MAX_BATCH_AGE_SECONDS and
            API_CALL_INTERVAL_SECONDS. `config_problems` compares `MAX_BATCH_AGE < BATCH_WINDOW`, also false for nan,
            so `/config BATCH_WINDOW_SECONDS nan` (admin level, not owner-only) is stored and written to .env.
            `inf` is accepted for MAX_BATCH_AGE_SECONDS and API_CALL_INTERVAL_SECONDS (an interval of inf stalls
            the dispatcher). I did not run the bot with these values; checked standalone that `asyncio.sleep(float('nan'))` raises
            `ValueError: Invalid delay: NaN`, which is what a nan window or interval would reach if it is used as a sleep time.
Change:     In `parse`, after converting, raise `ValueError("must be a finite number")` when `kind is float` and the
            value is not finite.
Risk:       None for valid values; only nan/inf start being refused.
Status:     deferred to the TX bug hunt, task 10 (decisions.md:22)

## CL-TX-5: `_retry_after` passes through `inf`/`nan` and the client does not cap it
Kind:       suspected-bug (cross-area: the use is in api/client.py)
Where:      translatebot/api/parsing.py:_retry_after; consumed in translatebot/api/client.py:_record_failure
Evidence:   `_retry_after({"Retry-After": "inf"})` returns inf (pinned in test_retry_after); `_record_failure` then
            does `cooldown = max(retry_after, backoff)`, so the key is cooled down until `time.monotonic() + inf`
            (never usable again until restart); with inf, `cooldown // 60` is nan and `int(nan)` in the alert text raises
            ValueError (checked standalone) inside `_record_failure`, before `cooldown_until` is set.
            A large finite value (e.g. 10 years) has the same effect, because only the doubling backoff is capped at
            MAX_RATE_LIMIT_COOLDOWN, not the server's number. An HTTP-date Retry-After (allowed by the HTTP spec)
            is ignored (returns None) and the 60 s backoff is used instead.
Change:     In `_retry_after` return None for non-finite values; in api/client.py clamp `retry_after` to
            MAX_RATE_LIMIT_COOLDOWN before the max(). (HTTP-date parsing: not proposed.)
Risk:       A server that really needs more than 10 minutes would be retried earlier (and rate-limited again).
Status:     deferred to the TX bug hunt, task 10 (decisions.md:22)

## CL-TX-6: A model that names the language ("English") is not recognised as the target language
Kind:       suspected-bug
Where:      translatebot/api/parsing.py:_result_from_entry (uses config.same_language)
Evidence:   The prompt asks for a two-letter code, but `same_language("English", "en")` is False (it compares
            `code.split("-")[0]`). pinned: test_result_from_entry_label_truncated_to_16_chars. When the model answers
            source_language "English" and returns a translation that differs from the original in any way (e.g.
            fixed spelling), the item is posted as a translation "English -> en" instead of being skipped.
            Related: the 16-character cut means "English (heavily misspelled chat slang)" becomes "English (heavily"
            (see split-notes-kickoff.md, ST note about the live stats key).
Change:     Treat a source_language equal to the target language's English name (a small map from the langdetect
            codes, or a lowercase compare against `Locale`-style names) as the target language. Needs a decision on
            how far to go (only English? all codes?), so I only propose it and leave the design to the bug hunt (task 10).
Risk:       More items skipped as "already in the target language": a message the model labelled with a language name
            that matched the target would no longer be posted.
Status:     deferred to the TX bug hunt, task 10 (decisions.md:22)

## CL-TX-7: A malformed number in .env crashes at import with a bare traceback
Kind:       behaviour-change
Where:      translatebot/config.py module level: `OWNER_USER_ID`, `CACHE_MAX_ENTRIES`, `CACHE_MAX_CHARS`,
            `RANGE_TRANSLATE_COOLDOWN`, `PASSWORD_ATTEMPT_COOLDOWN`, `RANGE_QUEUE_MAX`, and `_id_set` (WATCHED_CHANNEL_IDS,
            IGNORED_USER_IDS)
Evidence:   `int(os.getenv("OWNER_USER_ID") or "0")` raises ValueError when the value is e.g. `abc` or `12 34`;
            `_id_set` does the same (pinned: test_id_set). The error happens while `translatebot.config` is imported,
            before `load_config()` can print its friendly list ("X is missing"), so the user sees a Python traceback
            and, for a list, no hint which entry is wrong.
Change:     Parse these through helpers that record the problem, and have `load_config()` report them in its
            error list like the SETTINGS ones. The constants are module-level values, so they must keep a
            usable default when the value is bad. Needs care: tests/conftest.py and `set_constant` rely on the names staying plain
            module attributes.
Risk:       Moderate: touches the import-time path used by every module. No effect for a valid .env.
Status:     deferred to the bug-fix waves (decisions.md:22)

## CL-TX-8: Indonesian chat is detected as Tagalog
Kind:       suspected-bug (no code change proposed here)
Where:      translatebot/text.py:detect_foreign_language
Evidence:   "wkwk iya bang nanti malam kita main bareng ya" -> `tl` (tests/pin/TX/test_pin_text.py, probes_core corpus;
            split-notes-kickoff.md). The label feeds stats and `translation_embed`, and `tl` != `id` could
            matter for per-language stats.
Change:     None proposed: this is langdetect's model limit with a fixed seed. Listed so task 10 (TX bug hunt) can decide
            whether a confidence margin between the top two languages or a minimum length per language is wanted.
Risk:       -
Status:     deferred to the TX bug hunt, task 10 (decisions.md:22)
