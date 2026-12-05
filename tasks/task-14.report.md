# Task 14 report: multi-server design spike

## Approach
- I read every module of `translatebot/` at 7d31947, after the menu rework.
- I located each `cfg`/env/state read by grep and recorded it as file:line.
- I classified each one as server-only, guild (global default plus server override), global or per-user.
- I wrote contract v2 so that its first step, a plumbing task, preserves behaviour. All behaviour changes follow
  in parallel tasks with disjoint files.

## Built
- `tasks/proposals/multi-server.md`. This is the only deliverable; no code was written.
  - §1: the inventory with file:line (16 SETTINGS, env constants, bot runtime state, the stores already per server).
  - §2: leaks L1–L8 for reconciliation with the hunts. L6 is CL-BT-1.
  - §3: contracts v2:
    - `Setting.scope`;
    - `data/guild_config.json` (raw text per key, plus a `migrated_env` flag);
    - `GuildSettings` and `bot.settings_for(guild_id)`;
    - revision per guild;
    - alert routing per server;
    - the dedicated channel per server;
    - `/config show|set|reset` with a `scope` option, and its permissions;
    - the `.env` migration in `on_ready`;
    - the snapshot and contract changes.
  - §4: task split M1 → M2a/M2b/M2c → M3.
  - §5: risks. §6: questions Q1–Q9.

## Checks
- Done-check: the proposal exists and cites file:line for each global. I spot-checked the cites with `sed -n`
  (config.py:191, base.py:33, core.py:376/461/570, client.py:31, cache.py:47/62, admin.py:123, collect.py:32-38).
- The task split has disjoint Owns within each batch, with one declared exception: `commands/translate.py` is
  shared between M2a and M2c by block. M2a owns the context-menu block (lines 32-52); M2c owns the rest.
- `check` was not run: the task changes no code or tests.

## Assumptions
- Server-only settings never inherit the `.env` value; `.env` is only migration input for them. Otherwise a
  dedicated channel in one server would leak into others.
- Settings keep their raw typed text, like `.env`, and are parsed on load.
- `/config` turns into a subcommand group, following the decisions.md 23 regroup style.
- `API_CALL_INTERVAL_SECONDS`, `ENABLE_REASONING` and `REASONING_EFFORT` become owner only. Today any server's
  admin can change them (L8). This is a proposed behaviour change.

## Open issues / for other tasks
- Q3 (`WATCHED_CHANNEL_IDS`, possibly set in the live `.env`, which I did not read) and Q5 (CL-BT-1 fallback) change
  the design. The other questions only tune it.
- The hunts' `Multi-server: yes` findings should map onto L1–L8 and fold into M2a–c.
- The Discord limits in §5 (the 100-server verification cap, privileged intents, 2,500-server sharding) are from
  memory, not verified online; no web search was made, to keep queries off this machine.
