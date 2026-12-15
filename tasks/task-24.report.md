# Task 24 report: 1/G shared translations channel exclusion

## Findings
- BH-BT-2: fixed (as decided: exclusion list, not a permission check). Cause: `_output_channel` sent every public post to the dedicated channel whatever the source. Files: `stores/guild.py` (AutoTranslateStore.set_excluded / is_excluded / excluded_channels, `excluded` loaded with the per-entry rule via `_id_set`, always dumped sorted), `bot/core.py` (`_post_translations` + new `_excluded_from_dedicated`; `_output_channel(pending, dedicated, excluded=False)` keeps its static form), `commands/moderation.py` (`/autotranslate exclude excluded:on|off channel?`, list field). Tests: `tests/regress/test_bt_2_excluded_channel.py` (13: excluded, thread of excluded, not excluded, reaction, non-dedicated mode, command on/off, mode note, mod-only, list line and its absence, old file, one bad ID, parent rule).
- Duration description (decisions.md last line): `/autotranslate mute` option `duration` now "Duration (e.g. 30m, 2h, 7d; at most 365d). Leave empty for indefinite."

## Approvals
`tasks/approved-changes/task-24.tsv`: `command * autotranslate` x2 (W4 contract line; duration line), `store * auto_translate.json`. NOTE: the duration decisions.md line is not in this worktree's decisions.md (only in main's), so `check` here fails the approvals loader until the orchestrator merges decisions.md. I ran `check` with that line appended temporarily (then restored): PASS (930 passed, 1 skipped, 48 xfailed).

## Tests changed (decision: W4 contract changes, shape `excluded` always present)
- tests/pin/ST/test_pin_guild.py (4 store-shape asserts), tests/pin/CM/test_glossary_moderation.py (3 saved-json asserts; full list embed gains the Excluded field), tests/menu/test_menu.py (exclude subcommand in the menu; list fields).
- Outside the original Owns, approved by main: tests/regress/test_st_6_bad_entries.py (3 expected dicts gain `"excluded": set()`).
- tests/hunt/CM list test needed NO edit: the Excluded field is the last field, so indexes are unchanged.

## Additions
Store: `set_excluded`, `is_excluded`, `excluded_channels`; core: `TranslateBot._excluded_from_dedicated`. Fixture: guild 111 `"excluded": [3003]`, guild 222 `"excluded": []` (shape is always present).

## Assumptions
- The list line is an embed field named "Excluded from the translations channel" with "<#a>, <#b>" as value, placed last (after Muted), omitted when empty; capped near 1000 characters with ", …and N total".
- Reaction translations in an excluded channel also post in the channel (they go through the same `_output_channel`).

## Checks
check PASS (see above). check-scope --label task-24: changed areas in my files are moderation register / /autotranslate / AutoTranslateStore / stores guild pin-st; the other CHANGED rows come from earlier tasks (baseline comparison is cumulative). `_output_channel` probe unchanged (default `excluded=False`).
