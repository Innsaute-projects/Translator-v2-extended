# Task 18 report: 1/A config loading

Approach: fixed each cause in `translatebot/config.py`; no other file needed. app.py unchanged (it already logs
every `load_config()` error and exits 1).

## Findings
- BH-TX-1 fixed. Cause: `load_dotenv` interpolated `${NAME}`. Now `_load_env_file()` (new, called at import) uses
  `load_dotenv(ENV_FILE, interpolate=False)`. Test: tests/hunt/TX/test_hunt_config.py::test_config_value_is_not_expanded_from_other_env_variables
  (un-marked; changed minimally to load through `config._load_env_file()` instead of `dotenv_values`, which
  interpolates and would not have tested the fix).
- BH-TX-2 fixed. Cause: nan/inf passed the one-sided checks. `_number` refuses non-finite floats with
  "must be a finite number" (before the bounds check, so a 0..1 setting says the same for inf). /config shows it through
  its existing "❌ Invalid value for `KEY`: ..." path. Tests: hunt `test_number_refuses_non_finite_values`,
  `test_config_command_refuses_a_nan_batch_window` (un-marked); new tests/regress/test_tx_2_finite_number_reply.py (exact text).
- BH-TX-5 fixed (absorbs CL-TX-7). Cause: int()/float() at import. New `_env_number(env_name, kind, default)` and
  `_id_set` record problems in `_ENV_PROBLEMS` (name -> text) and keep a usable default (a bad ID-list entry is skipped,
  the good ones kept). `load_config()` appends them after the settings errors and does not add "OWNER_USER_ID is missing"
  when the value was malformed. nan/inf and over-4300-digit numbers count as malformed. Tests: hunt
  `test_id_set_with_a_bad_entry_does_not_raise` (un-marked); new tests/regress/test_tx_5_bad_env_values.py.

## Tests changed
- tests/pin/TX/test_pin_config.py::test_number_nan_and_inf: asserted the old accept-nan/inf behaviour; now asserts
  "must be a finite number" (decision: INDEX 1A, BH-TX-2).
- tests/pin/TX/test_pin_config.py::test_id_set: asserted ValueError on a bad entry; now {1} returned (BH-TX-5).
- Hunt tests for TX-2/TX-5 that call `_id_set` isolate `_ENV_PROBLEMS` with monkeypatch so a bad entry does not leak into other tests.

## Additions (new top-level names for the module map)
`translatebot.config`: `_load_env_file`, `_env_number`, `_ENV_PROBLEMS`; `import math`. New problem texts:
"<VAR> must be a whole number, got '<raw>'" / "... must be a finite number, got ..." and
"<VAR> has entries that are not whole numbers: 'abc'". No settings keys, store shapes or commands changed.

## Checks
- `scripts/check.sh`: PASS (807 passed, 1 skipped, 79 xfailed).
- `check-scope --label task-18`: 6 areas changed, all in translatebot/config.py parsers (`_number` float 0..1, >0, >=0 in
  pin and tx probes: nan/inf now refused). Inside Owns, explained by BH-TX-2.

## Open
None. `MAX_MUTE_SECONDS` untouched. Module-level constants stay plain attributes (set_constant works).
