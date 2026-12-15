# Task 22 report: /ask channel history

Per finding:
- BH-ST-8 (+ merged BH-CM-2): FIXED. Cause: `/ask` read history with the bot's permissions only. Fix in `commands/ask.py:ask_command`: if `channel_history` > 0 and not `_can_read(interaction.permissions)` (imported from helpers), reply ephemeral "❌ You need Read Message History in this channel to use `channel_history`." (decision W6) before the quota is charged and before any model or history call. Tests: tests/hunt/ST `test_ask_channel_history_needs_the_askers_read_permission` (un-marked, assertion adapted), tests/hunt/CM `test_ask_channel_history_needs_read_message_history` (un-marked), new tests/regress/test_st_8_ask_channel_history_refused.py (ephemeral reply, no model request, no quota used).
- BH-CM-3: FIXED. Cause: one-pass `.replace("</channel_history>", "")` could rebuild the tag. Fix in `_channel_history_note`: repeat the removal until none remains. Test: tests/hunt/CM `test_a_message_cannot_close_the_channel_history_fence` (un-marked).

Tests changed: the ST-8 hunt test previously asserted a request was made and lacked the secret; now asserts no model request plus the W6 reply (decision W6). No pin tests needed changes.
Additions: constant `_NO_HISTORY_ACCESS` in ask.py (private, reply text above). No settings, stores or commands changed.
Checks: `check` PASS (797 passed, 1 skipped, 85 xfailed). check-scope --label task-22: only `ask.py:_channel_history_note[cm]` reported changed (inside Owns).
Assumptions: the refusal comes before the daily-quota charge so a refused call costs nothing. Only the exact lowercase closing tag is stripped, as before.

## Review fixes
- DM: the Read Message History gate now applies only when `interaction.guild is not None` (in a DM `interaction.permissions` is empty). Test: `test_a_dm_is_not_refused` in tests/regress/test_st_8_ask_channel_history_refused.py.
- Fence: the closing tag is removed by `_CLOSING_TAG = re.compile(r"<\s*/\s*channel_history\s*>", re.IGNORECASE)`, repeated until unchanged (new private name in ask.py). Test: parametrised `test_closing_tag_variants_cannot_close_the_channel_history_fence` added to tests/hunt/CM/test_hunt_ask_admin.py (uppercase, inner space, spaced slash, nested mixed case).
- check PASS (802 passed, 1 skipped, 85 xfailed); check-scope unchanged (ask.py only).
- Gate condition is `interaction.guild_id is not None` (guild is None when the server is not cached); the fake DM interaction has guild_id None.
