# Task 19 report (1/B stores)
Findings (all fixed; hunt tests in tests/hunt/ST/test_hunt_st.py un-marked and passing):
- ST-1 fixed. Cause: nothing created data/. `JsonStore.save` makes the dir (0700) first. Test: test_a_save_creates_the_data_directory_when_it_is_missing.
- ST-2 fixed. Cause: a failed load started empty and the next save overwrote the file. `JsonStore.__init__` + new `_keep_bad_copy` copy the file to `<file>.<UTC YYYYmmdd-HHMMSS>.bad` (0600) at load when anything was dropped. Tests: hunt ST-2, regress/test_st_2_bad_copy.py.
- ST-3 fixed. Cause: read as utf-8. `JsonStore.__init__` reads `utf-8-sig`. Test: test_a_file_with_a_utf8_bom_loads.
- ST-4, ST-6 fixed. Cause: one comprehension with no per-entry guard. New `JsonStore._skip_if_bad(what)` context manager (logs "Skipped a bad entry in <file> (<what>): <error>") and `_id_set`; every `load()` (GuildAuth, AutoTranslate, Mute, Glossary, Stats, AskConfig, ApiKey) reads entry by entry, nested where it applies (channel, user, term, ask field). A non-dict file still fails whole. Tests: hunt ST-4, ST-6; regress/test_st_6_bad_entries.py.
- ST-5 fixed. Cause: unchecked field types. new `keys._key_from_file`: name/url/api_key/model must be str, interval int/float (not bool), finite, >= 0; else the key is skipped. Type checks also in the guild/stats stores (new `base._checked`, `usage._checked_stats`). Tests: hunt ST-5, regress/test_st_5_key_fields.py.
- ST-10 fixed (W8). Cause: umask mode. Every write goes through the `base._owner_only` opener (create 0600 and fchmod an existing tmp). Tests: hunt ST-10, regress/test_st_10_owner_only.py (all 8 stores, over a 0644 file).
- ST-17 fixed. `ApiKey.api_key = field(repr=False)`. Test: test_an_api_key_object_does_not_print_its_secret.
- ST-7 store half fixed. `JsonStore.unsaved` (False at construction, set by each save()). `GuildAuthStore.authorize` and `revoke` (same cause) log success only after a good save. Mutators keep their return values. Tests: hunt ST-7 (adapted to assert `store.unsaved`), regress/test_st_7_store_flag.py.

Tests changed: tests/pin/ST/test_pin_keys.py `..._discards_all_keys` -> `..._skips_only_that_key` (W2: asserted the old ST-4 behaviour). The ST-7 hunt test was adapted as INDEX 1B says.
Additions: `JsonStore.unsaved`, `JsonStore._skip_if_bad`, `JsonStore._id_set`, `JsonStore._keep_bad_copy` (methods); top-level `stores.base._owner_only`, `stores.base._checked`, `stores.usage._checked_stats`, `api.keys._key_from_file` (for the module map). Log lines: "Skipped a bad entry in %s (%s): %s", "Kept a copy of %s as %s." (warning), "Failed to keep a copy of %s: %s". No reply texts, store shapes or snapshots changed; no approvals file.

Checks: `scripts/check.sh` PASS (831 passed, 1 skipped, 77 xfailed); check-seams PASS; check-scope --label task-19: 1 area CHANGED, translatebot/api/keys.py:ApiKey.__repr__[hunt-st] (ST-17), inside Owns.
Scope: keys.py ApiKey.__repr__ is BH-ST-17. The load/save changes are not covered by any probe, so they are not listed; all of them are in stores/{base,guild,usage}.py and api/keys.py (Owns).

Assumptions: the `.bad` name keeps the whole file name (`api_keys.json.20261215-101500.bad`); a data dir the bot creates is 0700; if the .bad copy itself fails it is logged only, and saves are not blocked; values that never failed before (e.g. `bool(access_enabled)`, `str(system_prompt)`) are left as they were, and an int interval stays an int (dump unchanged).
Open: task 25 reads `store.unsaved` after each mutator. Files that are never re-saved keep their old mode (W8 says "written"). tests/regress/test_st_7_store_flag.py is mine; task 25's test_st_7_* files should use another name.
