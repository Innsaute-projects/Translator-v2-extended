# Task 6 report (cleanup, AREA TX)
Base 6d87539. Owns: config.py, text.py, prompts.py, api/parsing.py. Behaviour unchanged except the two approved proposals below (decisions.md:20).

**Approach.** Pinned first (own commit), then readability-only commits, then proposals for everything else.
The four files were already short and flat (longest function ~35 lines, no nesting over 3), so the cleanup is small.

**Built**
- `tests/pin/TX/` (4 files, 160+ cases): characterization of every parser, loader, detector, helper, prompt render,
  reply parser and budget function, odd results included (e.g. `_flag("ture")` is False, `_number` lets nan through,
  `<:name:abc>` passes `_force_emoji`, "English" is not seen as target `en`). `test_probes_run.py` makes sure the probes run.
- `tests/diff/probes_pin_tx.py`: 8 differential probe groups (areas suffixed `[pin]`), ~100 inputs per parser.
- Commit 2, docs only: docstrings on all public/private helpers, why-comments (constants, SETTINGS order, cfg, seed),
  module docstring of config.py now describes import side effects. One non-comment edit rode along: the invisible
  U+FE0F literal in `text._emoji_key` is now written `"️"` (same string; the commit message says "no code change", it is this).
- Commit 3, helpers: `detect_foreign_language` uses two early returns (same order, same short-circuit);
  `_SECONDS_PER_UNIT` module constant for `_parse_duration`; `api/parsing._entries_by_id` extracted from `_parse_batch`.
  New top-level names (not in the module map, no seam test breaks): `_SECONDS_PER_UNIT`, `_entries_by_id`.
- `tasks/proposals/cleanup-TX.md`: CL-TX-1..8 (see below).

**Checks.** `scripts/check.sh` PASS (234 passed, 1 skipped) after every commit; `check-scope --label task-6` UNCHANGED
(108 areas, includes the new probes) before the proposals were applied. No function in Owns over ~60 lines.
No old tests changed; no approved-changes lines (no contract change).

**Approved and applied (one commit each, with tests)**
- CL-TX-1 (24e4651): deleted `config._text`. Test: `test_unused_text_parser_is_gone`. tests/seams/module_map.json NOT edited: the
  orchestrator removes the `"_text"` entry at merge (`check-seams` names only `_text` until then).
- CL-TX-3: `_flag` accepts 1/true/yes/on and 0/false/no/off (any case), else `ValueError("must be 'true' or 'false'")`; blank is
  rejected by the parser (so `/config ENABLE_REASONING ""` answers the invalid-value error) while a blank .env value still falls back to
  the default at startup. Pins updated: `test_flag` (typos and blank moved to `test_flag_rejects_everything_else`), probe `_flag` now
  catches ValueError. New: `test_load_config_blank_flag_falls_back_to_the_default`, `tests/pin/TX/test_config_command_flag.py` (/config
  typo and blank refused, "off" persisted).
- No contract snapshot changed, so no `tasks/approved-changes/task-6.tsv` rows.

**Scope (check-scope --label task-6 after the proposals):** CHANGED `translatebot/config.py:SETTINGS/ENABLE_REASONING` and my probe
`translatebot/config.py:parsers[pin]/_flag`: both are CL-TX-3 (typos and blank now ValueError instead of False). Nothing else changed.
Checks: `scripts/check.sh` PASS (243 passed, 1 skipped).

**Other proposals:** CL-TX-2 approved, applied by the orchestrator after the merge (no code change here). CL-TX-7 deferred to the waves.
CL-TX-4, 5, 6, 8 go to the TX hunt (task 10) (decisions.md:22). Statuses are in tasks/proposals/cleanup-TX.md.

**Assumptions.** Kept `_number`'s original two-if validation (flattening it added nesting). Constants such as `ITEM_OVERHEAD_CHARS` stay
in api/parsing.py until CL-TX-2 is applied. Nothing was run against live `.env`/`data/`.
