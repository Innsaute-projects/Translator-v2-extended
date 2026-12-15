# Task 21 report: 1D mute duration

Approach: the cause is the parser, so `_parse_duration` now returns None unless the value is more than 0 and at most `MAX_MUTE_SECONDS`. It refuses an over-long digit string by length before `int()`, so any digit count is safe. `/autotranslate mute` tells out-of-range from malformed with a new `_is_duration_shape`.

## Findings
- BH-TX-4: fixed. Cause: no bounds in `_parse_duration`. Files: `translatebot/text.py` (`_parse_duration`, new `_DURATION_RE`, `_is_duration_shape`), `translatebot/commands/moderation.py` (`autotranslate_mute`: range reply). Tests: the five `tests/hunt/TX/test_hunt_text.py` BH-TX-4 tests (decorators removed, unchanged otherwise), plus `tests/regress/test_tx_4_mute_duration_bounds.py`.
- BH-CM-8 (duplicate): fixed by the same change. Tests: `test_a_zero_mute_duration_is_refused` and `test_a_huge_mute_duration_gets_a_clear_answer` (decorators removed).
- BH-ST-9 (duplicate): fixed by the same change. `test_a_huge_mute_duration_is_handled` in `tests/hunt/ST/test_hunt_st.py` replaced by a command-level test (a 400-digit duration gets the range reply and nothing is stored), as the INDEX asked.

## Tests changed
- `tests/pin/TX/test_pin_text.py::test_parse_duration`: "0m" now None (decision W1); added bounds cases (365d, 366d, huge digit counts, leading zeros).
- `tests/pin/CM/test_glossary_moderation.py`: `..._zero_length_mute_is_reported_then_dropped` replaced by `..._out_of_range_duration_is_refused` (0s, 0m, 366d, 400 and 5000 digits). The old test pinned the wrong behaviour.
- Note: hunt `test_parsed_duration_can_be_stored` now trivially passes (`mute(..., None)`); left as is, since it is another task's wording.

## Additions
- New top-level names (module map): `text._is_duration_shape`, `text._DURATION_RE`. `_parse_duration` is annotated `Optional[int]`; it already returned an int.
- New reply: "❌ Duration must be between 1s and 365d. Leave it empty to mute indefinitely." The malformed-format reply is unchanged. Row in `tasks/approved-changes/task-21.tsv`.
- `text.py` now imports `MAX_MUTE_SECONDS` from config.

## Checks
- `scripts/check.sh`: PASS (822 passed, 1 skipped, 80 xfailed).
- `check-scope --label task-21`: 4 areas changed, all inside Owns: `moderation.py:register[cm]` (range reply), `text.py:_parse_duration` and its two helper probes (bounds).

## Open
- The `duration` option description was not touched (command-snapshot change, not decided).
