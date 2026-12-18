# Task 39 report: dead-code cleanup of translatebot/

Approach: phase 1 wrote tasks/proposals/cleanup-2.md (CL-DC-1..10, plus CL-DC-11 added at your request); phase 2 merged `restructure`
(task 40) and applied each approved item as its own commit.

Built (one commit per item, in this order):
- CL-DC-1 `MAX_LANGUAGE_LABEL`, CL-DC-2 `SETTING_SCOPES`, CL-DC-3 `display_setting` deleted (module_map names removed).
- CL-DC-5 `_preceding_messages` folded into `gather_context`; CL-DC-6 `_edit_language` -> `_foreign_language`, also used by `on_message`;
  CL-DC-7 direct return in `_translate_text_or_message`.
- CL-DC-8 plan-code tags (D1..D4, A4, MS-1, W8, W3, W3-D3, "contract v2") removed from comments, wrong "single-file order" comment fixed,
  `detect_foreign_language` docstring re-wrapped. CL-DC-9 16 one-line docstrings; usage.py `_positive_or_zero`/`_positive` ->
  `_non_negative`/`_at_least_one`. CL-DC-10 ask.py constants moved above `register`.
- CL-DC-11 `/stats` is now `commands/stats.py` (`register(bot)`, called right after glossary in `register_commands`).
- CL-DC-4 (remove the one-time .env migration) was applied in df3da38 and then taken out again on the orchestrator's instruction: the
  migration has not run on the host yet, so it stays. Done as a forward commit restoring the pre-CL-DC-4 files (no history rewrite).

Checks (final): `check` PASS (1272 passed, 1 skipped, 16 xfailed); `check-seams` PASS; `check-scope --label task-39 --base 0baa23f`
UNCHANGED (170 areas); pyflakes clean; find-unused lists only the `main` false positive.

Tests changed: CL-DC-1 one assertion; CL-DC-3 two pin tests now call `display_value(getattr(cfg, key))` (kept, not deleted) and the probe in
tests/diff/probes_pin_tx.py (row and its key renamed to `...display_value[pin]`). No approval row is needed (none of the applied items
changes a snapshot).

Scope: all changed areas are inside translatebot/ plus the tests named above; check-scope UNCHANGED.

Assumptions: none left open. Open: plan.md's file table still lists /stats under commands/glossary.py (not mine to edit).
