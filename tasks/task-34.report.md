# Task 34 report: 2/A model reply parsing

Approach: one normaliser `normalize_language` in config.py (names + ISO 639-2 + regional codes -> langdetect code, else "unknown"); parsing applies it when the result is built, StatsStore applies it to old rows on load. SKIP, missing-entry and 1-based-id rules changed in parsing.py only.

Per finding
- BH-TX-7 fixed (W2-1): label compared/stored literally. `config.normalize_language`; `parsing._result_from_entry` stores the normalised code (no more 16-char cut; `MAX_LANGUAGE_LABEL` stays in config, now unused by parsing); `StatsStore._read_counters` merges by_language rows into normalised keys on load (in memory; written with the next save). Tests: hunt `test_source_language_that_names_the_target_counts_as_the_target` (marker removed), regress `test_tx_7_language_labels.py` (table + stats merge).
- BH-TX-8 fixed (W2-2): `_is_skip` is now `value.strip() == "SKIP"`; affects `_is_whole_skip` too (bare `skip.`, `` `SKIP` `` and `{"translations": "skip."}` are no longer a whole skip). Hunt test marker removed.
- BH-TX-9 fixed (W2-3): `_parse_batch`: an item with no entry fails (log text now "treating it as failed"). Hunt test marker removed.
- BH-TX-10 fixed (W2-3): `_entries_by_id(entries, single, item_count)`: ids exactly 1..n shift down by one. Hunt marker removed; regress `test_tx_10_one_based_ids.py`.

Tests changed (decisions W2-1..W2-3)
- tests/hunt/TX/test_hunt_parsing.py: markers removed from the four; `test_item_missing_from_the_reply_is_skipped` -> `..._fails`; TX-9 and TX-10 assertions made exact.
- tests/pin/TX/test_pin_prompts_parsing.py: `test_is_skip`, `test_is_whole_skip`, label tests (truncation test replaced by unrecognised -> "unknown"; language name -> code), skip variants, stringify (`['fr']` -> "unknown"), missing entry/empty entries/single-id tests now expect failed.
- tests/pin/CM/test_translate.py (task 35's file, approved by main): two range tests, footer "2 message(s)..." (missing entry now fails) plus comments; names unchanged.

Additions: `normalize_language` (config.py, top-level, add to module map). No store shape or snapshot change; no approved-changes file.

Checks: `check` PASS (1163 passed, 1 skipped, 29 xfailed). check-scope task-34: 8 areas, all in parsing.py (_parse_batch, _is_skip, _is_whole_skip, _result_from_entry; probes cover pin/tx), each explained above. Stats load not probed by check-scope.

Assumptions / notes
- "zh" -> "zh-cn"; Hant/TW/HK/MO -> "zh-tw"; Cantonese -> "zh-tw"; "English (US)"-style names map by their first word.
- The target language (from /translate language:) is still compared as typed via `same_language` (BH-TX-15 area, not touched).
- Old stats rows are only rewritten on disk at the next save.

## Review round 1 (verify defects)
1. Typed target name vs normalised label: `config.same_language` now compares both sides through `normalize_language` (base of the normalised codes); when either side is "unknown" it falls back to the old base-code comparison, so two unrecognised labels are not equal. translate.py untouched. Regress: `test_typed_target_name_matches_the_models_label` in tests/regress/test_tx_7_language_labels.py (typed "english", model "English" -> skipped, source "en").
2. Recognition is no longer limited to langdetect profiles: `_LANGUAGE_ALIASES` (config.py) now holds every ISO 639-1 code with its English name(s) and ISO 639-2 code(s), plus zh-cn/zh-tw; nb/nn (Bokmal, Nynorsk) count as "no". Only labels outside that set are "unknown". Tests: "Latin"/"la", "Esperanto" -> "eo" (and a stats row merge la/Esperanto/eo), alias uniqueness check.
Check: PASS (1176 passed, 1 skipped, 29 xfailed).
