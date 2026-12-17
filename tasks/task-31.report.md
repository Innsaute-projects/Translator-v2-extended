# Task 31: glossary cap (D2)

Findings (all fixed; the cap is the fix for BH-TX-11, per D2):
- BH-ST-12 fixed. Cause: no bound on count or length. `GlossaryStore.refusal()` returns duplicate / too_long / full, and `add()` refuses on any of them. Test: hunt ST `test_the_glossary_cannot_grow_without_bound`.
- BH-CM-5 fixed. Cause: no cap, and the list and add replies were sent unchecked. `glossary_add` gives the two refusal texts; `glossary_list` pages. Tests: hunt CM `test_glossary_list_still_answers_after_many_terms`, `test_glossary_add_of_a_long_term_is_refused_not_saved_behind_an_error`.
- BH-TX-11 fixed by the cap (prompts and budgets untouched). Test: hunt TX `test_big_glossary_does_not_truncate_every_message`.

Built:
- translatebot/stores/guild.py (GlossaryStore only): `refusal(guild_id, term)`, `add` uses it. A glossary already over the cap loads as is and only refuses new terms.
- translatebot/commands/glossary.py: add/remove also require `_require_activated` (after the mod check, so plain members still get the mod denial); add replies "❌ Keep a term to 50 characters or fewer." and "❌ The glossary is full (100 terms). Remove one first." (duplicate is checked first); `list` gains `page: int = 1` ("Page number (default 1)"), pages under 2,000 characters, footer "-# Page {p} of {n}. Use `page:` to see more." only when n > 1, a page below 1 or past the end shows the first or last page; an over-long legacy term is cut with "…" so the list can't break. New private name `_glossary_pages` (glossary.py), no new public names.
- tests/regress/test_cm_5_glossary_cap.py (8 tests). tasks/approved-changes/task-31.tsv: `command * glossary`.

Tests changed:
- Hunt tests (markers removed, minimal edits): CM `test_glossary_list_still_answers_after_many_terms` (80-char terms are refused now, so 60 terms of 50 chars) and the long-term test (asserts the refusal text and that the term is not stored); ST adds a count assertion; TX uses the largest glossary the cap allows (100 x 50) instead of 20 x 1000.
- Outside Owns, with main's approval: tests/menu/test_menu.py line 47 only (`"glossary list": [("page", False)]`); tests/diff/probes_cm.py `_glossary` only (terms `"x" * 43`, so 50 chars with the `term00-` prefix).

Checks: `check` PASS (980 passed, 44 xfailed); `check-seams` PASS; `check-scope --label task-31`: 3 areas CHANGED, all glossary.py / GlossaryStore.add / the /glossary command snapshot, inside Owns.

Assumptions: the duplicate check comes before the length and count checks; the length is counted after strip.
Open: none.
