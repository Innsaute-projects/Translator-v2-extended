# Multi-server design spike (task 14): per-server configuration, contract v2 proposal

Status: proposed (nothing here is approved). Code read at the batch-3 base 7d31947, after the menu rework
(tasks 15–16, decisions.md 23–32). All `file:line` references are to that commit.

Goal (decisions.md 10): one bot process serves many Discord servers (guilds). Each server has its own
configuration, and nothing one server does changes another.

## 0. Summary
- The per-server **data** is mostly per-server already: activation, auto-translate switches, mutes, glossary and
  stats are all keyed by guild (section 1.4).
- The per-server **settings** are not. All 16 `SETTINGS` live in one process-wide `cfg`, and `/config` in any
  activated server rewrites them for every server. Its own reply says so: "This setting is bot-wide — it affects
  every server" (`commands/admin.py:123`). `WATCHED_CHANNEL_IDS` and the config `revision` are also process-wide.
- Proposal:
  - Each setting gets a **scope**: `server` (server-only), `guild` (global default plus a server override) or
    `global` (owner only).
  - Server overrides go in a new `data/guild_config.json`. Every caller reads `bot.settings_for(guild_id)`.
  - `/config` becomes `show | set | reset` with a `scope` option.
  - The cache revision is counted per guild.
  - Alerts about one server go to that server's log channel.
  - The dedicated translations channel is per server. This removes the cross-server half of CL-BT-1.
- Build order:
  1. A behaviour-preserving plumbing task (M1).
  2. Three parallel behaviour tasks on disjoint files (M2a–c).
  3. An isolation test suite (M3).
- Twelve questions for the user (section 6). Q3 (`WATCHED_CHANNEL_IDS`) and Q5 (dedicated-channel fallback) change
  the design. The others only tune it.
- Hosting check (512 MB RAM, 1 GB disk; section 5.1):
  - The base process is 112 MB, and the translation cache is at most about 60 MB. Neither grows with the number of
    servers.
  - The member cache does grow with servers, at about 1 KB per member; its default must change for many or large
    servers (Q10).
  - On disk, only unrotated logs are a risk (Q12).

## 1. Inventory of process-globals
Scope legend:
- **server**: server-only. It has no global value, and each server sets its own.
- **guild**: a global default plus an optional server override.
- **global**: one value for the whole bot.
- **per-user**: keyed by user, the same in every server.

### 1.1 The 16 `SETTINGS` (`translatebot/config.py:197-214`, loaded into `cfg` by `load_config` at `config.py:231`, changed by `/config` at `commands/admin.py:99-118`)
| Setting | Defined | Read at | Today | Proposed | Why |
|---|---|---|---|---|---|
| `TARGET_LANGUAGE` | config.py:198 | text.py:57 (detection); core.py:297, 388, 429, 452, 457, 529, 552; translate.py:46, 49, 131, 189; on_ready log core.py:161 | global; `/config` bumps the global revision (admin.py:111-112) | **guild** | the language a server reads in is the main per-server choice |
| `BATCH_WINDOW_SECONDS` | config.py:199 | core.py:347; config.py:224; log core.py:161 | global | **guild** | batches are per channel (core.py:333), so a per-server window is free |
| `MAX_BATCH_AGE_SECONDS` | config.py:200 | core.py:342; config.py:224 | global | **guild** | same as above; the cross rule (config.py:224) is checked per server |
| `API_CALL_INTERVAL_SECONDS` | config.py:201 | api/client.py:71 (pacing of the shared key pool); commands/apikey.py:71 | global, **changeable by any server's admin** | **global, owner only** | paces the owner's key pool for all servers |
| `ASK_DAILY_LIMIT` | config.py:202 | commands/ask.py:45, 47 | global, owner only | **global** | `/ask` is the owner's bot-wide feature (decisions.md 25, 31) |
| `OUTPUT_MODE` | config.py:203 | core.py:164, 487, 506; config.py:226; log core.py:161 | global | **server** | a dedicated channel belongs to one server |
| `TRANSLATIONS_CHANNEL_ID` | config.py:204 | core.py:164-165, 493, 497; config.py:226 | global; any id the bot can see, **even another server's channel** | **server** (must be a channel of that server) | see L3, L4 |
| `MAX_CONTEXT_TOKENS` | config.py:205 | context.py:89, 101; api/parsing.py:27; api/client.py:232; translate.py:251 | global, owner only | **global** | cost per call; the batch budget of the shared pool |
| `LANGDETECT_CONFIDENCE_THRESHOLD` | config.py:206 | text.py:57 | global | **guild** | language mix differs per server |
| `MIN_TEXT_LENGTH` | config.py:207 | text.py:46 | global | **guild** | same |
| `MAX_CONTEXT_MESSAGES` | config.py:208 | context.py:64, 80 | global | **guild** | bounded by the global `MAX_CONTEXT_TOKENS` budget anyway |
| `TRANSLATION_NOTE_PERSONALITY` | config.py:209 | prompts.py:69-70 (via api/client.py:193, 210 and api/parsing.py:32) | global; bumps the global revision | **guild** | a server's tone; batches are already one guild per call (core.py:426-441) |
| `ENABLE_REASONING` | config.py:210 | api/client.py:124 | global, **changeable by any server's admin** | **global, owner only** | cost of the owner's API |
| `REASONING_EFFORT` | config.py:211 | api/client.py:125 | global, **changeable by any server's admin** | **global, owner only** | same |
| `LOG_CHANNEL_ID` | config.py:212 | core.py:104 (`notify_log_channel`), called from client.py:159, 170 (key alerts), core.py:470 (`_fail_all`), core.py:584 (`_alert_post_failure`) | global: **every server's alerts go to one channel**, which any server's admin can point anywhere | **guild** (server override must be a channel of that server) | per-server alerts go to the server's own channel, else to the global one; bot-wide alerts (API keys) only to the global one |
| `FORCE_TRANSLATE_EMOJI` | config.py:213 | core.py:270, 549; commands/helpers.py:72 (`_on_demand_note`, used at moderation.py:64); log core.py:162 | global | **guild** | custom emoji `<:name:id>` belong to one server |

### 1.2 Other environment values (`config.py:44-53`, fixed at startup)
| Name | Defined | Read at | Proposed | Notes |
|---|---|---|---|---|
| `TOKEN`, `MASTER_PASSWORD`, `OWNER_USER_ID` | config.py:44-46 | app.py:19; admin.py:61; helpers.py:15, stores/usage.py:104, 108, 116 | global | the owner activates servers (`/password`) and owns keys and `/ask` |
| `WATCHED_CHANNEL_IDS` | config.py:47 | text.py:62-66 (`_channel_is_watched`) ← core.py:194 (auto), core.py:283 (reaction), translate.py:36-38 (context menu, whose reply names the variable) | **server, or dropped (Q3)** | channel ids are unique across Discord. Setting it for one server leaves every other server's channels unwatched (L1) |
| `IGNORED_USER_IDS` | config.py:48 | core.py:190 | global | user ids are global (other bots, abusers). Per-server muting already exists: `/autotranslate mute` |
| `CACHE_MAX_ENTRIES`, `CACHE_MAX_CHARS` | config.py:49-50 | cache.py:30; shown by `/stats` (commands/glossary.py:65) | global | one cache, one memory budget: at most about 60 MB at the default caps (section 5.1, Q11). `/stats` shows the bot-wide cache size in every server (harmless; note only) |
| `RANGE_TRANSLATE_COOLDOWN` | config.py:51 | translate.py:96-100, 110, 119 | per-user (global) | the cooldown follows the user across servers; that is fine |
| `PASSWORD_ATTEMPT_COOLDOWN` | config.py:52 | admin.py:51-59 | per-user (global) | owner-only command |
| `RANGE_QUEUE_MAX` | config.py:53 | translate.py:102-104, 111, 117 (`bot.range_queue_size`) | **both**: the global cap stays, plus a per-server cap | one server can fill all 3 slots and block every other server (L7) |

### 1.3 Runtime state on the bot (`bot/core.py:43-76`) and in stores
| State | Where | Proposed | Notes |
|---|---|---|---|
| `bot.revision` (config revision) | core.py:54, bumped at core.py:96-99 from admin.py:112, glossary.py:23, 36; read at core.py:260, 296, 304, 309, 383, 447; translate.py:46, 260 | **guild** (`revision_for(guild_id)`) | a glossary or language change in one server makes every server's cached translations stale (L5). Wasted API calls, not wrong output |
| Cache key `(message_id, language)` + revision | cache.py:47-62 | key unchanged | message ids are unique across servers, so entries never collide. Only the revision changes (to per guild). Shared LRU capacity is global (perf note) |
| `_reaction_translated` (message → revision) | core.py:71, 260, 304 | stores `revision_for(guild)` | follows the revision |
| `_batches` (per channel) | core.py:63, 326-360 | unchanged | already per channel, so per server |
| `_queue` and `_take_packed` | core.py:64, 402-441 | global queue, packed per guild (already). Round-robin by guild optional (Q6) | first in, first out across servers: a busy server delays the others (no wrong results) |
| API key pool, `TranslationAPIClient` | core.py:43-45; api/client.py:31-87 | global | the owner's keys and spending |
| `/ask` quota (`usage_day`, `usage_count`) and allow-list | stores/usage.py:72-131; ask.py:45 | global (Q7) | owner's feature |
| `/ask` history | core.py:57; ask.py:58-61, 108 | per-user (global) | the user's own conversation follows them between servers; channel history is not stored in it |
| `password_cooldowns` | core.py:58; admin.py:52, 59 | per-user (global) | |
| `range_cooldowns`, `range_queue_size` | core.py:59-60; translate.py:96-119 | per-user / both | see `RANGE_QUEUE_MAX` |
| `_translated`, `_deleted`, `_posts` (bounded at 5000) | core.py:70-74 | global | keyed by message id; one shared capacity (perf note) |
| `_post_failure_alerts` | core.py:76, 575-585 | unchanged (per channel) | the alert goes to the channel's server (section 3.5) |
| `CommandSyncStore` | stores/usage.py:61 | global | commands are synced globally, not per server |

### 1.4 Already per server (no change)
`GuildAuthStore` (stores/guild.py:10), `AutoTranslateStore` (guild.py:36), `MuteStore` (guild.py:88),
`GlossaryStore` (guild.py:134), `StatsStore` (stores/usage.py:16). Every reply about them uses `_guild_id(interaction)`.

## 2. Cross-server leaks today (for reconciliation with the hunts' `Multi-server: yes` findings)
| Id | What happens | Where | Severity |
|---|---|---|---|
| L1 | `WATCHED_CHANNEL_IDS` set for one server makes every other server's channels unwatched: no auto-translation, no reaction translation, and the context menu refuses | text.py:62-66 | wrong-result |
| L2 | `/config` in any activated server changes the 14 non-owner settings for all servers, `TARGET_LANGUAGE` included | admin.py:86-118 | wrong-result |
| L3 | An admin of server A can set `LOG_CHANNEL_ID` to a channel in server B. The bot then posts every server's alerts (channel ids, error text) there | admin.py:99-101 (no guild check); core.py:104 | security/abuse |
| L4 | An admin of server A can set `TRANSLATIONS_CHANNEL_ID` to a channel in server B. B's public translations then go to that channel, which may be hidden or unwanted; other servers keep posting in their source channels | core.py:493, 509 | abuse |
| L5 | A glossary or language change in one server bumps the global revision, so every server's cache goes stale | core.py:96-99; glossary.py:23, 36; admin.py:112 | perf |
| L6 | **CL-BT-1**: with `dedicated_channel` set and that channel unreachable, `_output_channel` returns None for every message. Every server loses its public posts, not only the server that owns the channel | core.py:487-511; pinned by tests/pin/BT/test_core.py:424 | wrong-result |
| L7 | One server can hold all `RANGE_QUEUE_MAX` range slots | translate.py:102 | abuse (minor) |
| L8 | Any server's admin can change the pacing and cost of the owner's API (`API_CALL_INTERVAL_SECONDS`, `ENABLE_REASONING`, `REASONING_EFFORT`) | config.py:201, 210, 211 (not `owner_only`) | abuse |

CL-BT-1 cross-check:
- With the dedicated channel per server (section 3.6), a missing channel affects only the server that set it.
- What that server sees when its own channel is missing is still a choice: post in the source channel (proposed)
  or post nothing (today). This is Q5. If the BT hunt files a finding for it, that finding folds into task M2a.

## 3. Proposed contracts (v2)

### 3.1 Setting scope (`translatebot/config.py`)
- `Setting` gains `scope: str`, one of `"server"`, `"guild"` or `"global"`.
- `owner_only` is replaced by `scope == "global"`. This changes a contract field, so it needs approval.
- Assignments (as in table 1.1):
  - `server`: `OUTPUT_MODE`, `TRANSLATIONS_CHANNEL_ID`, and `WATCHED_CHANNEL_IDS` if Q3 picks option B.
  - `global`: `API_CALL_INTERVAL_SECONDS`, `ASK_DAILY_LIMIT`, `MAX_CONTEXT_TOKENS`, `ENABLE_REASONING`,
    `REASONING_EFFORT`.
  - `guild`: the other nine.
- The SETTINGS order (the `/config` order) is unchanged.
- `config_problems()` becomes `config_problems(settings)` and checks one set of effective values. It runs at
  startup for the global values, and for the server's effective values on every `/config set`.

### 3.2 Store: `data/guild_config.json` (`translatebot/stores/guild_config.py`, class `GuildConfigStore`)
```json
{"migrated_env": true,
 "guilds": {"111": {"TARGET_LANGUAGE": "ja", "OUTPUT_MODE": "dedicated_channel", "TRANSLATIONS_CHANNEL_ID": "1110001"},
            "222": {"FORCE_TRANSLATE_EMOJI": "off"}}}
```
- Values are the **raw text as typed** (stripped), the same as `.env` keeps them (admin.py:114-116). On load, each
  value is parsed with its `Setting.parse`.
- A key that is unknown, of `global` scope, or fails to parse is logged and ignored, so the server falls back to the
  global value. A bad file never stops the bot (the same rule as `JsonStore`).
- A missing key means "inherit". A missing guild means "inherit everything". The file is absent until something
  is written to it.
- `migrated_env` records that the one-time `.env` migration (section 3.8) has run.
- Methods:
  - `settings_for(guild_id: Optional[int]) -> GuildSettings`;
  - `set(guild_id, key, raw) -> None`, which validates first and raises ValueError with the user-facing reason;
  - `clear(guild_id, key) -> bool`;
  - `overrides(guild_id) -> Dict[str, str]`.
- Kept when the bot leaves a server, as glossary and mutes are today (Q8).

### 3.3 Accessor
- `GuildSettings` lives in `config.py`, so that every layer can import it. It is a read-only snapshot of a server's
  effective settings.
- Attribute access uses the same names as `cfg` (`s.TARGET_LANGUAGE`). There is also
  `s.source(key) -> "server" | "global" | "default"`, used by `/config show`.
- Resolution order for each key:
  - `server` scope: the server override, else the built-in default. The global `.env` value is never inherited:
    it is only migration input.
  - `guild` scope: the server override, then the global value in `cfg` (from `.env` or `/config set
    scope:global`), then the built-in default (already folded into `cfg` by `load_config`).
  - `global` scope: `cfg` only.
  - `settings_for(None)` (DMs, startup, bot-wide alerts) gives the global values.
- **The one accessor every caller uses: `bot.settings_for(guild_id) -> GuildSettings`**, which delegates to
  `bot.guild_config`.
  - Take one snapshot per operation (per event, command or batch flush) and pass it down. Then a `/config`
    change in the middle of an operation never splits it.
  - Lower layers never look settings up: they receive values or the snapshot as parameters.
- Signature changes, all made in M1 (task split below):
  - `detect_foreign_language(text, settings)` (text.py:43);
  - `_channel_is_watched(channel, settings)` (text.py:62), only for Q3 option B; option A deletes it;
  - `render_prompt(template, target_language, glossary_terms, personality)` (prompts.py:65);
  - `batch_budget(target_language, glossary_terms, personality)` (api/parsing.py:30);
  - `translate_batch(..., personality=)` and `translate_single(..., personality=)` (api/client.py:188, 205);
  - `gather_context(message, max_messages)` (context.py:85);
  - `_on_demand_note(settings)` (helpers.py:70);
  - `TranslateBot.translate_message(message, target_language)` reads its server's settings itself.
- Global-scope keys may still be read from `cfg` directly (client.py:71, 124-125; ask.py:45; context.py and
  parsing.py budget).
- A static test bans `cfg.<server or guild key>` outside `config.py` and `stores/guild_config.py`.

### 3.4 Revision per server (`bot/core.py`)
- `revision_for(guild_id) -> Tuple[int, int]` returns `(global revision, that server's revision)`.
  - `bump_revision(guild_id: Optional[int])`: None bumps the global part (a global `/config set`); a guild id
    bumps only that server's part.
- The cache and `_reaction_translated` compare revisions by equality only, so a tuple works there unchanged.
- In-memory only; nothing persisted changes.

### 3.5 Log channel routing
- `notify_log_channel(text, guild_id: Optional[int] = None)`.
  - Alerts about one server go to that server's effective `LOG_CHANNEL_ID`: its override, else the global one.
    These are post failures (core.py:570, 496-497), flush failures (core.py:376, the channel's server) and batch
    call failures (core.py:461, the pack's server).
  - Bot-wide alerts (API key failures, client.py:159, 170) go only to the global channel.
- The server override must be a channel of that server (checked by `/config set`, and checked again when used).
  This closes L3.

### 3.6 Dedicated translations channel per server (closes L4, L6)
- `_post_translations` resolves the dedicated channel per entry's server, from that server's `OUTPUT_MODE` and
  `TRANSLATIONS_CHANNEL_ID`.
- A server's channel must belong to it (validated on set, and when used).
- An unreachable channel alerts that server's log channel (once per 10 minutes, as today) and then, per Q5, either
  posts in the source channel (recommended) or posts nothing.

### 3.7 Who may change what, and `/config` per server
- `/config` becomes a group. It stays one top-level command, so the count stays 14.
  - `/config show [key]`: without a key, an ephemeral embed with every setting's effective value and its source
    (this server / global / default). With a key, that one setting. The owner also sees the global value.
  - `/config set key value [scope: server|global]`: `scope` defaults to `server`. `global`-scope keys are always
    set globally.
  - `/config reset key [scope]`: removes the server override (back to inheriting), or with `scope:global` removes
    the `.env` line (back to the built-in default).
- Permissions:
  - Server overrides: that server's owner or an Administrator (today's `_require_admin`), and the bot owner too (Q4).
  - Global values and `global` keys: bot owner only.
  - `scope:global` on a `server` key is refused.
  - Every subcommand still requires an activated server (`_require_activated`).
- Validation:
  - the setting's own parser;
  - channel ids must be channels of this server;
  - `config_problems` runs on the server's effective values (e.g. `dedicated_channel` without a channel is
    refused). On failure, nothing is saved.
- Replies:
  - a server change ends with "-# This setting applies to this server only.";
  - a global change keeps "-# This setting is bot-wide — it affects every server." (admin.py:123), shown to the
    owner only.
- `invalidates_cache` keys bump `revision_for` that server, or the global part for a global change.

### 3.8 Migration of today's `.env`
- `guild` and `global` keys need nothing: `.env` stays the global value, and every server inherits it, so the first
  day behaves as before for them.
- `server` keys need a one-time migration, in `on_ready` (channels are cached by then), guarded by
  `migrated_env`. `on_ready` fires again on every reconnect, hence the guard.
  - If `.env` has `OUTPUT_MODE=dedicated_channel` and `TRANSLATIONS_CHANNEL_ID` resolves to a channel of server G,
    write both keys into `guilds[G]`.
  - If the channel can't be resolved, log a warning and migrate nothing. That server then posts in its source
    channels.
  - Set `migrated_env`, then save. The `.env` lines stay where they are, ignored, and the docs say so.
- `WATCHED_CHANNEL_IDS` (Q3):
  - **Option A (recommended): drop it.** For each server G owning listed channels, set the auto-translate server
    switch off and each listed channel on (`AutoTranslateStore`). Auto-translation stays as it is.
    On-demand translation (reaction, context menu, `/translate`) becomes available in G's other channels too.
    Servers with no listed channel start working, which fixes L1.
  - **Option B:** a server-scope `WATCHED_CHANNEL_IDS` setting (comma-separated channel ids of that server),
    migrated the same way. Servers with no listed channel become "all watched".
- `LOG_CHANNEL_ID` stays the global value; servers may add their own. `IGNORED_USER_IDS` and all other
  environment values are unchanged.
- No existing `data/` file changes shape. `guild_config.json` is new.

### 3.9 Contract snapshots and other contracts that would change
| Kind | Item | Change |
|---|---|---|
| command | `*\|config` | becomes the `show`/`set`/`reset` group with the options above (decisions line to add) |
| command | `*\|Translate` | unchanged; only the reply text "see `WATCHED_CHANNEL_IDS`" (translate.py:38) changes or goes (Q3) |
| store | `*\|guild_config.json` | new entry; `fixtures/data/guild_config.json` (orchestrator) with guild 111 overriding `TARGET_LANGUAGE` and a dedicated channel, and guild 222 none |
| prompt | `render_prompt` scenarios | **text unchanged**; `tests/snapshots/collect.py:32-38` passes `personality=` instead of patching `cfg` (orchestrator file) |
| — | plan.md Data shapes | add the `guild_config.json` row; note that `.env` `OUTPUT_MODE` and `TRANSLATIONS_CHANNEL_ID` are migration input only |
| — | Module map | new names: `GuildSettings` (config), `GuildConfigStore` (stores.guild_config), `TranslateBot.settings_for`/`revision_for`; layering puts `stores.guild_config` beside `stores.guild` |
| — | `Setting` | `scope` replaces `owner_only` (config.py:191) |
| — | Seams | `test_bot_store_attributes` adds `guild_config`; new static ban on `cfg.<server/guild key>` |
| — | Pinned reply texts | `/config` replies (tests/pin/CM/test_admin_apikey.py:20), the context-menu "not watched" text, and `test_dedicated_channel_missing_posts_nothing_and_alerts` (Q5) |

## 4. Task split (proposed; Owns are disjoint within each batch)
Batch M1 runs alone. It is behaviour-preserving, so `check-scope` stays UNCHANGED.

**Task M1: Settings plumbing [owner, opus].**
- Owns:
  - `translatebot/config.py`;
  - `translatebot/stores/guild_config.py` (new);
  - `translatebot/{text,prompts,context}.py`;
  - `translatebot/api/{parsing,client}.py`;
  - `translatebot/bot/core.py`;
  - `translatebot/commands/{helpers,translate,moderation,glossary,ask}.py`;
  - the signature-only call-site updates in `tests/pin/**`;
  - `tests/multi/test_settings.py`, `tests/diff/probes_multi.py`.
- Does:
  - `Setting.scope` (`owner_only` kept, as a derived property, until M2b);
  - `GuildSettings`, `GuildConfigStore`, `bot.guild_config`, `bot.settings_for`;
  - `revision_for` and `bump_revision(guild_id=None)`, still counting one global revision;
  - every read in table 1.1 goes through a snapshot, and the signature changes of 3.3 are made;
  - the empty `bot.range_queue_by_guild: Dict[int, int]` that M2c will use.
- With no `guild_config.json`, behaviour is identical.
- Does NOT: change `/config` or any reply, or migrate anything.
- Done-check:
  - `check` PASS;
  - `check-scope --label M1` UNCHANGED;
  - the static ban test passes, except in `admin.py`, which M2b converts.

Batch M2 runs three tasks in parallel, each changing behaviour:

**Task M2a: Per-server pipeline [owner, opus].**
- Owns:
  - `bot/core.py`, `text.py`;
  - `commands/translate.py`, **only the `Translate` context-menu block** (translate.py:32-52 at 7d31947);
  - `tests/pin/BT/test_core.py`, `tests/multi/test_pipeline.py`, `tasks/approved-changes/task-M2a.tsv`.
- Does:
  - per-server revision (3.4);
  - log routing (3.5);
  - the per-server dedicated channel and the Q5 fallback (3.6);
  - the `on_ready` migration (3.8);
  - the whole Q3 option: `_channel_is_watched` in text.py and its three callers (core.py:194, 283 and
    translate.py:36-38), together, so no other task depends on it;
  - round-robin in `_take_packed`, only if Q6 says so;
  - only if Q10 says yes, the member cache change (section 5.1). This adds `commands/moderation.py` (the
    `/autotranslate list` lookup) to M2a's files.
- Shared: `commands/translate.py` with M2c. M2a edits only the context-menu block and M2c everything else; the
  hunks are disjoint.

**Task M2b: `/config` per server [owner, opus].**
- Owns: `commands/admin.py`, `config.py` (scope assignments, `config_problems(settings)`, removing `owner_only`),
  `tests/pin/CM/test_admin_apikey.py`, `tests/multi/test_config.py`, `tasks/approved-changes/task-M2b.tsv`
  (the `*|config` command row).
- Does: 3.1 and 3.7.

**Task M2c: Range fairness [owner, sonnet].**
- Owns: `commands/translate.py` except the context-menu block (see M2a), `tests/pin/CM/test_translate.py`,
  `tests/multi/test_range.py`.
- Does: a per-server range cap beside the global `RANGE_QUEUE_MAX`. Proposed: `RANGE_QUEUE_PER_GUILD = 2`, a fixed
  constant in config.py. The orchestrator adds it at the M1 merge, because M2b owns config.py during M2.
  It counts in `bot.range_queue_by_guild`, which M1 adds to core.py's `__init__`. That keeps core.py out of M2c's
  files.

Done-check for each M2 task:
- `check` PASS;
- `check-scope --label <task>` changes only that task's areas;
- every snapshot change has an approval row citing its decisions.md line;
- one test per behaviour change, written with two guilds (111 and 222).

Batch M3, after M2:

**Task M3: Isolation suite [owner, sonnet].**
- Owns: `tests/multi/test_isolation.py`.
- Does: run guilds 111 and 222, with different settings, through `FakeDiscord`: auto-translation, reaction, the
  context menu, `/translate`, `/config show|set|reset`, alerts, revision and the dedicated channel. It asserts
  that nothing crosses between them. A failure is filed as a `finding`.

The orchestrator, before M1:
- the `guild_config.json` fixture;
- the contract v2 section in plan.md and decisions.md lines.

The orchestrator, after M2: the snapshot update, the module map and the seams.

## 5. Risks
- **A missed `cfg` read** leaves a setting quietly global. Mitigation: the static ban test (3.3), the M3 isolation
  suite, and grep evidence in M1's report.
- **Signature churn in M1** touches most modules and many pin tests at once. Mitigation:
  - M1 is behaviour-preserving and gated by `check-scope` UNCHANGED;
  - the owner may hand the mechanical call-site edits to builders.
- **The migration runs in `on_ready`**, which fires again on reconnect. Mitigation: the `migrated_env` flag is
  saved before the next await. An unresolvable channel is logged, not retried forever.
- **Behaviour changes users will notice:**
  - server admins lose `API_CALL_INTERVAL_SECONDS`, `ENABLE_REASONING` and `REASONING_EFFORT` (now owner only);
  - the dedicated-channel fallback (Q5);
  - wider on-demand translation under Q3 option A.
- **Command re-sync**: the `/config` payload changes, so the live bot re-syncs once on its next start.
- **One process, JSON files**: the stores assume a single writer (stores/base.py:33-42 swaps files without a
  lock). Two processes on one `data/` would lose writes (Q1).
- **Discord platform limits** (to confirm; not verified from this machine):
  - an unverified bot can join at most 100 servers;
  - past that, verification is needed, including approval of the privileged `message_content` and `members`
    intents the bot requests (core.py:39-40);
  - sharding (`AutoShardedBot`) becomes mandatory around 2,500 servers.
- **Shared API budget**: every server spends the owner's keys. No per-server quota exists (Q6).
- **Overlap with the hunts**: L1–L8 may come back as `Multi-server: yes` findings. The orchestrator maps them to
  M2a–c (section 2 gives the mapping by file).
- **Hosting limits** (512 MB RAM, 1 GB disk; decisions.md 34): see 5.1.

### 5.1 Hosting check: 512 MB RAM, 1 GB disk (decisions.md 34)
Method:
- I measured with a standalone script that does not import `translatebot`: the `.venv` libraries, plus a copy of
  the cache's entry layout filled to its caps. Peak RSS comes from `ru_maxrss`; the cache size from `tracemalloc`.
- Python 3.14.4 on this machine; the host may differ by a few MB.
- Figures marked *estimate* were not measured.

**RAM: one process, whatever the number of servers**
| Part | Size | Grows with servers? | Notes |
|---|---|---|---|
| Python + discord.py + aiohttp | 50 MB (measured) | no | |
| langdetect profiles (loaded on the first detection) | +62 MB → **112 MB base** (measured) | no | |
| Translation cache, typical messages (20,000 entries of about 310 characters) | **18 MB** (measured) | no; capped by `CACHE_MAX_ENTRIES` (config.py:49) | the entry cap binds first: 20,000 × 310 is about 6.2 M characters, far under the 20 M character cap |
| Translation cache at the 20 M character cap (config.py:50), CJK source text | **38 MB** (measured) | no | CJK text costs 2 bytes per character in Python |
| Same, emoji-heavy source text | **58 MB** (measured) | no | emoji cost 4 bytes per character; this is the cache's realistic worst case |
| discord.py message cache (`max_messages` default 1,000) | about 5–10 MB (*estimate*) | no | |
| Remembered message ids (`_translated`, `_deleted`, `_posts` and `_reaction_translated`, 5,000 each; core.py:70-74) | under 3 MB (*estimate*) | no | bounded |
| Per-server objects (guild, channels, roles, emoji) | about 50–200 KB per server (*estimate*) | **yes** | 100 servers is about 5–20 MB |
| **Member cache**: `intents.members = True` (core.py:40) makes discord.py download and keep **every member of every server** at startup (member chunking) | about 1 KB per member (*estimate*) | **yes, the largest by far** | 100 servers × 1,000 members is about 100 MB; 300,000 members across all servers is about 300 MB, which fills the 512 MB limit with the base |
| Stores, `/ask` history, cooldowns | under 1 MB per 100 servers (*estimate*) | slowly | `/ask` history is limited to allowed users × 12 turns |

Conclusions on RAM:
- The translation cache default is **safe**: at most about 60 MB, and the cap is bot-wide, so more servers don't
  raise it.
  - Lowering `CACHE_MAX_CHARS` to 8,000,000 would bound the worst case at about 25 MB without changing typical hit
    rates, since the entry cap binds first for normal messages.
  - It is an `.env` value, so the user can change it without a code change (Q11).
- The **member cache must change if the bot is meant for more than a few large servers** (Q10).
  - Only three places rely on cached members:
    - `guild.owner` in `on_guild_join` (core.py:170, 173): it DMs the server owner;
    - `guild.get_member` in `/autotranslate list` (moderation.py:103): it shows "(left server)" for any member not
      cached;
    - `channel.get_member` for private threads (helpers.py:100), which already falls back to `fetch_member`.
  - Proposed change:
    - pass `chunk_guilds_at_startup=False` and `member_cache_flags=MemberCacheFlags.from_intents(intents)` in
      `TranslateBot.__init__`;
    - `on_guild_join` uses `await guild.fetch_member(guild.owner_id)`;
    - `/autotranslate list` shows `<@uid>` mentions, which Discord renders itself, instead of the cache lookup.
  - The intent itself stays: interactions and reactions carry their member.
  - Files: core.py (M2a) and moderation.py. moderation.py is not in M2's Owns yet, so the orchestrator would add
    it to M2a.
- Budget at 100 servers of 500 members, with the member cache as it is today: about 112 + 60 + 50 + 10 + 10, which
  is about **240 MB**. That fits, with about 2× headroom for memory fragmentation, which Python does not return to
  the OS.
- At about 300,000 cached members in total, memory is exhausted. With the proposed change, the members held in
  memory are only those seen in events.

**Disk (1 GB)**
| Part | Size | Notes |
|---|---|---|
| Code | under 1 MB | |
| Virtualenv | 63 MB (measured, this machine's dev venv including pytest and vulture) | runtime-only dependencies are smaller |
| `data/` per server | about 1–2 KB (*estimate*): stats about 300 B, `guild_config.json` about 200 B, overrides, glossary, mutes | 1,000 servers is about 2 MB; files are rewritten whole with a `.tmp` swap (stores/base.py:33-42), so the peak is twice the largest file |
| **Logs** | about 150 B per translated message: "Queued message …" (core.py:349) plus "Sending …" per call (core.py:450), at INFO (config.py:31) | logs go to stdout. **If the host keeps stdout on the same disk without rotation**, 100,000 messages a day is about 15 MB a day, so 1 GB fills in about 2 months (Q12) |

Conclusion on disk: data and code are far under 1 GB, at any plausible number of servers. Only unrotated logs can
fill the disk.

## 6. Questions only the user can answer
1. **Q1, processes**: is "multiple servers" one bot process serving many servers (this design), or also several
   processes or hosts? Several processes would need a shared store (SQLite or a server database) and is a much
   larger change. Recommended: one process.
2. **Q2, scale**: about how many servers? Past 100 the bot needs Discord verification and privileged-intent
   approval (see Risks). Past about 2,500 it needs sharding.
3. **Q3, `WATCHED_CHANNEL_IDS`**: is it set in the live `.env`?
   - Option A (recommended): drop it and migrate the listed channels to `/autotranslate channel` overrides.
   - Option B: keep it as a per-server setting.
4. **Q4, who changes server settings**: server owner and Administrators (as today), and also the bot owner in any
   server? Recommended: both. Should server admins also control `BATCH_*` and `MAX_CONTEXT_MESSAGES`, which shape
   API use? Recommended: yes; `MAX_CONTEXT_TOKENS` stays global.
5. **Q5, unreachable dedicated channel**: post in the source channel (recommended), or post nothing (today)?
   This settles CL-BT-1.
6. **Q6, API fairness and cost**: is first-come order across servers fine, or should the dispatcher take turns by
   server? Is a per-server daily translation cap wanted? Recommended: neither for now; revisit if one server
   dominates.
7. **Q7, `/ask`**: stays bot-wide and owner-managed (one allow-list, one daily quota)? Recommended: yes
   (decisions.md 25, 31).
8. **Q8, leaving a server**: keep its settings (as glossary and mutes are kept today) or delete them?
   Recommended: keep.
9. **Q9, range queue**: a per-server cap of 2 out of the global 3? Recommended: yes.
10. **Q10, member cache (a default that must change for many or large servers)**: today the bot downloads and
    keeps every member of every server, about 1 KB each (core.py:40, section 5.1). That alone fills 512 MB at
    about 300,000 members in total.
    - Proposed: stop downloading members at startup.
      - `/autotranslate list` would show `<@id>` mentions instead of looking up names.
      - Joining a server would fetch its owner to send the activation DM.
    - Recommended: yes, if the bot will serve more than a few servers of a few thousand members each.
11. **Q11, translation cache size**: keep `CACHE_MAX_CHARS` at 20,000,000 (worst case about 60 MB), or lower the
    default to 8,000,000 (about 25 MB)? Recommended: lower it. Normal hit rates don't change, because the
    20,000-entry cap binds first. Either way it stays overridable in `.env`. If lowered, M2b changes the default
    at config.py:50.
12. **Q12, logs**: where does the host keep the bot's stdout? If it is on the same 1 GB disk without rotation, either
    rotate it, or move the two per-message INFO lines (core.py:349, 450) to DEBUG. Moving them is a log-text change,
    so it needs approval. Recommended: rotate on the host; keep the logs as they are.
