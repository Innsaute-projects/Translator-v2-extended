# Task 9 report: cleanup CM (commands/*, app.py)
Approach: pins first (5 builder tickets, one test file each, plus my own differential probes), committed alone; then
behaviour-preserving cleanup in four single-kind commits; everything that would change behaviour went to
tasks/proposals/cleanup-CM.md. No command callback got a docstring: discord.py reads callback docstrings into the
command payload. Approved proposals (step 4) are still to come.

Commits: 9748f00 pin; 596612d guard fold; f1629f7 helper extraction; cd02450 flatten + spacing; 9c3a483 docstrings/comments.
(9db7e3b is the orchestrator's fake fix, cherry-picked as instructed.)
- tests/pin/CM/: test_helpers (50), test_admin_apikey (27), test_ask (35), test_glossary_moderation (45 cases),
  test_translate (44), test_probes_cm (1: the probes run cleanly and see real answers).
- tests/diff/probes_pin_cm.py: scripted command runs (glossary, moderation, admin, apikey+ask, no model calls) and
  helpers (is_owner/is_admin/_can_read/_on_demand_note/_readable_channel); store saves captured in memory.
- helpers.py: new `_require_guild_admin` replaces 7 copies of `_require_guild(...) or not _require_admin(...)`;
  `_readable_channel` private-thread branch flattened (same short-circuit order, same get_member call).
- translate.py: `run_translate`/`translate_range` closures moved to module level as `_run_translate(bot, ...)`,
  `_translate_text_or_message`, `_translate_range`, `_fetch_range`, `_range_fits_budget`, `_translate_range_messages`,
  `_range_lines`, `_send_range`. ask.py: `_channel_history_note`, `_reply_embeds`. moderation.py: `_user_list`.
- New top-level names for module_map.json: commands.helpers._require_guild_admin; commands.translate._run_translate,
  _translate_text_or_message, _translate_range, _fetch_range, _range_fits_budget, _translate_range_messages,
  _range_lines, _send_range; commands.ask._channel_history_note, _reply_embeds; commands.moderation._user_list.

Checks: scripts/check.sh PASS (231 passed, 1 skipped: the snapshot-update test); check-seams PASS; check-scope
--label task-9 UNCHANGED (78 areas); pyflakes clean. No old tests changed; no snapshot approvals needed.
Long functions: each module's `register` (58-113 lines) stays long by design: it is a list of decorated closures over
`bot`, and discord.py builds each command's payload from the callback's signature. Every callback and helper is
under 45 lines.

Scope: no behaviour change; all edits inside translatebot/commands/** and app.py; tests in tests/pin/CM, probe in
tests/diff/probes_pin_cm.py.
Proposals (all suspected-bug, for the CM hunt): CL-CM-1 /ask channel_history skips the reader's permission check;
CL-CM-2 /translaterange ignores to_message's channel; CL-CM-3 "wait 0s"; CL-CM-4 /notmelist cuts mid-mention;
CL-CM-5 private-thread links crash (discord.Thread has no get_member). No unused code (find-unused: only app.main, used).
Oddities the pins record (for the hunt): see `# pinned as-is` comments in tests/pin/CM (e.g. "10.0s" cooldown text,
.env stores raw 'FR', /translaterange never counts translations, missing batch ids treated as skipped).

## Amendment (after review)
User answer (decisions.md:22): CL-CM-1..5 all go to the CM bug hunt, no code change in cleanup; each Status set accordingly. No further code changes.
