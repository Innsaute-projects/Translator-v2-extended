# Task 15 report: menu regroup and /notme removal
Approach: the old commands now live in three `app_commands.Group`s, and each subcommand keeps the body of the command it replaces: the same checks, replies and order.
The /notme opt-out is gone. That means `NotMeStore`, `bot.notme`, the opt-out check in `_auto_translate_applies` and /translatelock, plus the part of /translatemute that lifted a lock.
I updated the tests that pinned the old behaviour and added tests/menu/test_menu.py.

## Built
- commands/translate.py: `/translate message` (message, language?, query?), `/translate text` (text, language?, query?) and `/translate range` (from_message, to_message, language?).
  - `/translate range` checks the language right after the activation check, before the cooldown or queue slot is charged. `_translate_range` takes `target`; "" means the server language, read where it was before.
- commands/moderation.py: `/autotranslate server|channel|mute|unmute|list`.
  - `channel` defaults to `interaction.channel`.
  - `list` (was /notmelist) shows an embed titled "Auto-translate status" with three fields: Server-wide, Channel overrides (n), Muted by a mod (n).
  - New helpers `_on_off` and `_field_value`; the 1000-char cap moved from `_user_list` into `_field_value`.
- commands/glossary.py: `/glossary add|remove|list`, same bodies as before.
- stores/guild.py: `NotMeStore` deleted. New method `AutoTranslateStore.settings(guild_id) -> (enabled, [(channel_id, on)])`; it is read-only and creates no entry.
- bot/core.py: no `NotMeStore`, no `bot.notme`, no opt-out check. data/notme.json is no longer read or written and is left on disk.
- No new top-level names, so no module_map additions. The merge must remove `NotMeStore` from the map.

## Checks
- `scripts/check.sh`: PASS (705 passed, 1 skipped).
- `check-scope --base 5a51a4d`: 16 areas, all inside my Owns (see Scope).
- Approvals in tasks/approved-changes/task-15.tsv:
  - command rows for translate, translateto, translaterange and glossary, glossaryadd, glossaryremove, glossarylist cite decisions.md 23;
  - notme cites 24;
  - autotranslate, translatemute, translateunmute, translatelock and notmelist cite 26;
  - store notme.json cites 24.
  - I added no separate row for the smoke-test change: test_smoke.py is not a snapshot, the command rows above already cover the menu change, and an extra row would fail as stale.

## Tests updated, and the decision behind each
- tests/pin/CM/test_translate.py (23): now calls the subcommands. The "neither or both options" case became "blank message or text": the same reply, only reachable with a blank value now.
- tests/pin/CM/test_glossary_moderation.py (23, 24, 26):
  - renamed to the new command names;
  - deleted the /translatelock, /notme and mute-lifts-lock tests;
  - the /notmelist tests became /autotranslate list tests, with the new embed and truncation of both lists.
- tests/pin/BT/test_core.py (24): removed the "/notme user is ignored" row.
- tests/pin/ST/test_pin_guild.py (24): deleted the NotMeStore tests and added a `settings()` test.
- tests/flow/test_flows.py (23, 26): new command names.
- tests/test_smoke.py (23, 24, 26): the "23 commands" assert is now the exact sorted list of the 14 top-level names. You granted me this file.
- tests/diff/probes_pin_cm.py: new command names. A command one side lacks is recorded as "no such command".
- tests/diff/probes_core.py: removed the NotMeStore lines.
- tests/diff/probes_pin_st.py: removed probe areas `stores/guild.py:NotMeStore.set_locked[pin-st]` and the "notme" key of `stores/guild.py:*[pin-st]`.
- tests/snapshots/collect.py: NotMeStore removed from the store list.
- tests/fakes/README.md: command names and the notme.json users.
- New tests/menu/test_menu.py (32 tests):
  - option shape of every subcommand, and the removed commands are gone;
  - no reply text names a removed command;
  - each replaced behaviour, plus the new range language;
  - the former /notme user (201) and the former locked user (202) are now auto-translated;
  - notme.json is ignored and stays byte-identical; a missing notme.json is never created.

## Scope (check-scope against 5a51a4d)
- `commands:/<name>` for translate, translateto, translaterange, autotranslate, translatemute, translateunmute, translatelock, notme, notmelist, glossary, glossaryadd, glossaryremove, glossarylist: the menu change (23, 24, 26).
- `commands/glossary.py:register[pin-cm]` and `commands/moderation.py:register[pin-cm]`: the regrouped commands (23, 26).
- `bot/core.py:_auto_translate_applies[pin-bt]`: the former /notme user is now auto-translated (24).

## Assumptions
- A blank `message` or `text` keeps the old "❌ Provide either a `message` … not both." reply, because reply texts stay unchanged unless the table names them.
- The new /autotranslate list texts ("Auto-translate status", "Server-wide", "Channel overrides (n)", `<#id>: **ON**`) are my wording. The task table asked for that content but gave no exact text.

## Open (orchestrator, at merge)
- tests/seams/test_seams.py: its command list and the `notme` bot attribute.
- module_map.json: remove `NotMeStore`.
- plan.md: the "23 commands" text.
- The tests/fakes/world.py:234 docstring still gives 'glossaryadd' as an example. I don't own that file.

## Review fix 1 (verify CONCERNS)
- tests/diff/probes_pin_cm.py: dropped the broad `except KeyError`. New `_registered(bot, name)` checks the tree (top-level, then the Group's subcommand) before the call; only then is "no such command" recorded. Any other KeyError propagates. check.sh PASS (705); check-scope --base 5a51a4d: 16 areas, unchanged list.
- Fix 2 (blank /translate message|text replies) is on hold until the user confirms it; nothing changed for it.

## Review fix 2 (decisions.md 32, main checkout)
- commands/translate.py `_run_translate`: the unused input is now None (`text` for /translate message, `link` for /translate text). A blank value replies "❌ Provide a `message` (link or ID)." or "❌ Provide some `text` to translate." (ephemeral), at the old check's point: after activation and language, before the length check.
- tests/pin/CM/test_translate.py: the either/or test is replaced by one test per subcommand plus an order test. check.sh PASS (707); check-scope --base 5a51a4d: same 16 areas (no probe covers the blank path).
