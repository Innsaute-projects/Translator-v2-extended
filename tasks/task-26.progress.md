# Task 26 progress (M1 settings plumbing, behaviour-preserving)

## Plan
1. config.py: Setting.scope, GuildSettings snapshot, parse_raw helper.
2. stores/guild_config.py: GuildConfigStore (load/dump/settings_for/set/clear/overrides, migrated_env).
3. Signature changes (3.3) in text, prompts, parsing, client, context, helpers; callers in core.py and commands.
4. core.py: bot.guild_config, settings_for, revision_for, bump_revision(guild_id=None), range_queue_by_guild,
   on_demand_cooldowns + one claim helper; snapshot per operation.
5. Test call sites (pin + out-of-Owns pending answer), collect.py personality=, approval row.
6. tests/multi/test_settings.py (store, GuildSettings, static ban), tests/diff/probes_multi.py.
7. check, check-seams, check-scope --label task-26 (must be UNCHANGED), commit, report.

## Done
- read brief/plan/proposal; launched logged.

## Open questions (sent to main)
- Q-A out-of-Owns signature edits: tests/hunt/**, tests/menu/**, tests/diff/probes_*.py, collect.py store tuple.
- Q-B owner_only "derived" vs behaviour-preserving (A3 makes 3 more keys global).
- Q-C server-scope keys inherit cfg in M1 (else behaviour changes before the migration exists).

## Next
- implement 1-4.

## Update (after answers)
- Answers: Q-A yes (hunt/menu/probe signature edits, tests/diff/sigcompat.py, collect.py store tuple), Q-B yes (owner_only explicit),
  Q-C yes; the fallback rule lives in GuildConfigStore.settings_for (task 27 switches server keys with the migration).
- Done: config.py (scope, parse_raw, GuildSettings holder), stores/guild_config.py, signature changes, core.py
  plumbing, commands, all test call sites, collect.py, approval row, tests/multi/test_settings.py, tests/diff/probes_multi.py.
- Built (3cbf0c7, d0de006); verifier round 1 fixed (snapshot carried through the pipeline), report appended.
