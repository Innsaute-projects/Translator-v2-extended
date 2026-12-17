# Task 32 report: M3 isolation suite

**Approach.** One file, `tests/multi/test_isolation.py` (78 tests, tests only; no code changed). Alpha (111) and Beta (222) get different
settings (language, glossary, personality, emoji, output mode, log channel, windows, detection) and run through `FakeDiscord` on each path.
Every test asserts the server's own result and that the other server saw nothing. Sanity: I broke the code ten ways in a scratch copy
(guild-blind revision, queue packing, log routing, `on_message` settings, glossary, mutes, channel lookup, stats, dedicated-channel guild
check, emoji); the suite failed each time (two gaps found this way were closed with new tests).

**Paths covered.** Auto pipeline: language, glossary and personality in the prompt, detection (MIN_TEXT_LENGTH, confidence), context size,
batch window, queue packing of three interleaved items, a failed call, switches/mutes/IGNORED_USER_IDS. Edit and delete (also while queued).
Reaction (emoji per server, off in one, revision). Cache revision (a change in one server leaves the other's cache; a bot-wide change stales
both). Output channel (dedicated per server, exclusion, private/public threads, missing channel, another server's channel, alerts, bot-wide key
alerts). Context menu. `/translate` text, message and range (language, glossary, personality, cross-server link refused, also when discord.py
raises InvalidData). `/config show|set|reset`. `/autotranslate`, `/glossary` (caps, paging), `/stats`. Admin of one server has no rights in the
other. Owner-only utilities. Activation, `on_guild_remove`, unactivated server (333), `.env` migration, settings file and restart. `/ask`.
Range queue cap per server.

**Pinned as shared on purpose (contract v2).** One 5 s on-demand cooldown and one 60 s range cooldown per user across servers; `/ask`
quota and history per user; IGNORED_USER_IDS in every server; API key pool.

**Checks.** `check`: PASS (1125 passed, 1 skipped, 38 xfailed). `check-scope --label task-32`: UNCHANGED. No test of another task changed.

## Findings (one, xfail strict, `finding("MS-1")`)
- **MS-1 (low; the "shared capacity" perf note of the proposal, 1.3).** `_posts`, `_translated`, `_deleted` and `_reaction_translated`
  are `BoundedDict(5000)` shared by all servers. A busy server pushes a quiet server's messages out: deleting the quiet server's message
  then leaves its translation posted, and its edits are no longer re-translated. Test:
  `test_a_busy_server_does_not_make_the_bot_forget_a_quiet_servers_translations` (capacity scaled to 3). Fix options: accept, or one
  bound per server. Needs a decision (not covered by Q6 or Q11).

## Notes, no test or finding
- The translation cache (LRU, 20000 entries) is shared too: a busy server evicts a quiet one's entries (extra calls, never wrong output).
- `/config show` in any server shows the bot-wide LOG_CHANNEL_ID value (an id of a channel in the owner's server) as "bot-wide".
- A server's own LOG_CHANNEL_ID that is a channel of the server but unreachable loses the alert (no fallback to the global log).

**Assumptions.** Cross-server link tests use a user who is a member of both servers. Stats and cache-hit checks use differences, because
the fixture `stats.json` already holds counts.
