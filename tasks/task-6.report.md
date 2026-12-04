# Task 6 report (cleanup, AREA TX)
Base 6d87539. Owns: config.py, text.py, prompts.py, api/parsing.py. Behaviour unchanged; nothing deleted.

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
(108 areas, includes the new probes). No function in Owns over ~60 lines.
No old tests changed; no approved-changes lines (no contract change).

**Proposals awaiting approval** (none applied): CL-TX-1 delete unused `config._text` (also a module-map line);
CL-TX-2 move cooldown constants + `_log_request_failure` out of api/parsing (cross-area: client, keys, commands, module map);
CL-TX-3 `_flag` rejects typos; CL-TX-4 `_number` rejects nan/inf; CL-TX-5 `_retry_after` non-finite and uncapped
(inf cooldown, ValueError in the alert text; client side is task 8's file); CL-TX-6 language names ("English") not
matched to the target; CL-TX-7 bad numbers in .env crash at import with a traceback; CL-TX-8 Indonesian detected as Tagalog (no change proposed).

**Assumptions.** Kept `_number`'s original two-if validation (flattening it added nesting). `ITEM_OVERHEAD_CHARS` etc.
left in api/parsing.py (moving them is CL-TX-2). Nothing was run against live `.env`/`data/`.

**Open.** Step 4 (apply approved proposals, one commit and test each) waits for the user's answer, relayed by the orchestrator.
