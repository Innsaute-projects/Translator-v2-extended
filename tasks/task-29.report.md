# Task 29 report: M2c /translate commands

Approach: the on-demand cooldown, the per-server range cap and the ignored-user rule are added to `commands/translate.py` (everything except the `Translate` menu block, which is task 27's), using the helper and containers task 26 left in core.py.

Per finding / decision
- BH-CM-17 + BH-BT-9 (D4), `/translate text` and `message`: fixed. `_run_translate` calls `bot.claim_on_demand(user, ON_DEMAND_COOLDOWN)` after input validation, before the defer; inside the cooldown it replies "⏱️ Please wait {n}s before using this command again." (ephemeral, n = ceil, at least 1). The charge is given back when no model call is made (bad or unreadable link, ignored author, empty message). Range keeps its own 60 s. Test: tests/regress/test_cm_17_on_demand_cooldown.py (cooldown shared by text and message, per user, "1s" never "0s", refund).
- BH-BT-13 (D3) on `/translate message`: fixed. A linked message by an `IGNORED_USER_IDS` author replies "❌ I don't translate messages from this user." (no model call, no cooldown). Test: same regress file.
- D3 on `/translate range`: ignored users' messages are dropped right after the fetch (before the budget check and the model call). Test: tests/multi/test_range.py (guild 111).
- A4: `RANGE_QUEUE_PER_GUILD` per-server cap in `bot.range_queue_by_guild`; a third range from one server replies "⏱️ This server already has 2 range translations queued. Try again in a minute." (checked after the global queue check, charges nothing); slot released in `finally`, key deleted at 0. Test: tests/multi/test_range.py (gated model; guild 111 refused at 2 while guild 222 still goes; counts back to {} afterwards).

Tests changed: tests/pin/CM/test_translate.py `test_translate_link_only_goes_through_translate_message`: one line clears `flow_bot.on_demand_cooldowns` before its second call (it tests the cache, not the cooldown; D4). No other pin changed.
Additions: no new top-level names, settings keys or store keys. No approved-changes row (no command option, prompt or store shape changed; the reply texts are not snapshots).

Checks: `check` PASS (974 passed, 1 skipped, 48 xfailed); `check-seams` PASS; pyflakes clean. Tests fail on the old code (4 of 7 new ones; the others pin unchanged behaviour).
Scope (`check-scope --label task-29`): CHANGED 3 areas, all `translate.py:register[multi]`: `translate message`, `translate text` (the new cooldown: the probe makes several calls by one user, so the later ones now reply the wait, expected under D4) and `model` (the same probe's request list loses its calls to the cooled-down ones). Inside Owns.

Assumptions
- The cooldown is charged before the slow link fetch and refunded when no model call follows; an API failure keeps it charged (a call was made). Range refunds on API failure; the contract only says the shared cooldown applies.
- "skipped, like bot messages" (D3, range): range does not skip bot authors today, and I added no such rule; only ignored users are skipped.
- A range of only ignored users replies "Nothing in that range needs translating into `x`." and keeps its cooldown.
Open: no BH-CM-17 hunt test existed (finding was "suspicion"), so the proof is the regress file above. The decorative cooldown wording for `/translate range` (floor, BH-CM-12) is wave 2 and untouched.

## Review round 1 (concern 1)
Refunds are now guarded: `/translate text|message` remembers the stamp its claim wrote and gives the cooldown back only if `bot.on_demand_cooldowns[user]` is still that stamp; range's failure refund does the same on `range_cooldowns` (it restores only if the value is still its own charge). New test `test_a_refund_leaves_a_newer_stamp_from_another_path` in the CM-17 regress file. check PASS (975 passed).
