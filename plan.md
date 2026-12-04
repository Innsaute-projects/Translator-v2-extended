# Plan: translator — restructure for bug-review waves, then multi-server

Goal: turn the single-file Discord translation bot (git tag `baseline`, 2,651-line `main.py`) into a
`translatebot/` package of small modules **without changing behaviour**. Give it an offline test harness,
hunt for bugs area by area to feed `/wave`, and design per-server (multi-guild) configuration for approval.

## Contracts (version 1)
Agents never change this section. The orchestrator may add to it (a new optional field, a new function) and bumps the version. Changing or removing an existing item needs the user's explicit yes first.

### The split rule (tasks 1–3)
- Code moves **verbatim** from `git show baseline:main.py`. The only edits allowed are each module's import
  lines and a one-line module docstring. No renames, reformatting, reordering inside a block, fixes or new
  behaviour. A bug you notice goes into `tasks/findings/split-notes-task-N.md` (N = your task), one line each (file:function,
  what you saw). Never fix it.
- Two deliberate deviations, both already made in the scaffold:
  - `translatebot/config.py` computes `BASE_DIR` (repo root), `ENV_FILE` and `DATA_DIR` from
    `TRANSLATOR_ENV_FILE` / `TRANSLATOR_DATA_DIR`, and calls `load_dotenv(ENV_FILE)`;
  - `JsonStore.__init__` uses `self.path = config.DATA_DIR / self.filename`, with `from translatebot import config`.
    The attribute is read at construction time, so tests can redirect it.
- Proof of "unchanged": `scripts/check-scope.sh --label task-N` ends with `UNCHANGED`, and the contract
  snapshots pass with no approvals.

### Module map (the import contract)
`tests/seams/module_map.json` lists every top-level name of the original and the module it lives in now.
That file is the contract, and `tests/seams/test_seams.py::test_module_map` enforces it.

| Module | Baseline lines | Holds (abridged) | Task |
|---|---|---|---|
| `translatebot/config.py` | 33–231 | env, logging, constants, `Setting`, `SETTINGS`, `cfg`, `load_config` | kickoff (done) |
| `translatebot/text.py` | 238–335 | URL/mention regexes, `detect_foreign_language`, `_parse_duration`, `_truncate`, `_chunk_lines` … | 1 |
| `translatebot/prompts.py` | 342–403 | `BATCH_PROMPT`, `SINGLE_PROMPT`, `render_prompt` … | 1 |
| `translatebot/cache.py` | 410–480 | `TranslationResult`, `TranslationCache`, `BoundedDict` | 1 |
| `translatebot/stores/base.py` | 487–513 | `JsonStore` | 1 |
| `translatebot/stores/guild.py` | 516–702 | `GuildAuthStore`, `AutoTranslateStore`, `MuteStore`, `GlossaryStore`, `NotMeStore` | 1 |
| `translatebot/stores/usage.py` | 705–811 | `_empty_stats`, `StatsStore`, `CommandSyncStore`, `AskConfigStore` | 1 |
| `translatebot/context.py` | 818–895 | `format_context`, `gather_context`, `gather_channel_history` … | 1 |
| `translatebot/api/parsing.py` | 902–1059 | `TranslationItem`, budgets, `APIError`, `_extract_json`, `_parse_batch` … | 2 |
| `translatebot/api/keys.py` | 1062–1130 | `ApiKey`, `normalize_endpoint`, `ApiKeyStore` | 2 |
| `translatebot/api/client.py` | 1133–1325 | `TranslationAPIClient` | 2 |
| `translatebot/bot/batching.py` | 1332–1362 | `PendingMessage`, `TranslationBatch`, `QueuedItem` | 2 |
| `translatebot/bot/embeds.py` | 1365–1397 | `translation_embed`, `_followup` | 2 |
| `translatebot/bot/core.py` | 1400–1860 | `TranslateBot` | 2 |
| `translatebot/commands/helpers.py` | 1867–1969 | `is_owner`, `_require_*`, `_fetch_linked_message` … | 3 |
| `translatebot/commands/__init__.py` | 1976–2636 | `register_commands(bot) -> None` | 3 |
| `translatebot/app.py` | 2639–2647 | `main() -> None` | 3 |

Command groups (task 3's internal files; each has `register(bot: TranslateBot) -> None`, and
`register_commands` calls them in this order, which is the original order):

| File | Contents |
|---|---|
| `commands/admin.py` | `@bot.tree.error` handler, `/password`, `/status`, `/config` |
| `commands/apikey.py` | `apikey_group`, `key_name_autocomplete`, `/apikey add/list/remove` |
| `commands/ask.py` | `/ask`, `/asksystem`, `/askreset`, `/askallow`, `/askaccess` |
| `commands/moderation.py` | `/autotranslate`, `/translatemute`, `/translatelock`, `/translateunmute`, `/notme`, `/notmelist` |
| `commands/glossary.py` | `/glossaryadd`, `/glossaryremove`, `/glossarylist`, `/stats` |
| `commands/translate.py` | the `Translate` context menu, `run_translate`, `/translate`, `/translateto`, `/translaterange`, `translate_range` |

### Import rules
- Absolute imports only: `from translatebot.text import _truncate`. Private names keep their underscore and are
  imported across modules where the original used them.
- Layering (no cycles). A module imports only from modules earlier in this list:
  config → text → prompts → cache → stores.base → stores.guild, stores.usage → context → api.parsing →
  api.keys → api.client → bot.batching → bot.embeds → bot.core → commands.helpers → commands.* → app.
- One `cfg`, one `logger`, one `SETTINGS`: import the objects from `translatebot.config`. Never rebind a module
  global at runtime (the original never does; verified, there are no `global` statements).
- `main.py` at the repo root is only `from translatebot.app import main`. `python main.py` starts the bot.

### Data shapes (runtime state, `data/*.json`; exact examples in `fixtures/data/`)
| File | Shape |
|---|---|
| `authorized_servers.json` | `{"authorized_guild_ids": [int]}` |
| `auto_translate.json` | `{"<guild>": {"enabled": bool, "channels": {"<channel>": bool}}}` |
| `translate_mute.json` | `{"<guild>": {"<user>": float unix-expiry \| null (indefinite)}}` |
| `glossary.json` | `{"<guild>": [str]}` |
| `notme.json` | `{"opted_out": {"<guild>": [int]}, "locked_users": {"<guild>": [int]}}` |
| `stats.json` | `{"<guild>": {"total": int, "by_language": {str: int}, "since": str \| null, "api_calls": int, "cache_hits": int}}` |
| `command_sync.json` | `{"fingerprint": str}` |
| `ask_config.json` | `{"system_prompt": str, "allowed_user_ids": [int], "access_enabled": bool, "usage_day": str, "usage_count": int}` |
| `api_keys.json` | `{"keys": [{"name": str, "url": str, "api_key": str, "model": str, "interval": float}]}` |

IDs are Discord snowflakes. JSON keys are strings and in-memory keys are ints. `.env` holds the settings in
`SETTINGS` plus `DISCORD_BOT_TOKEN`, `MASTER_PASSWORD`, `OWNER_USER_ID` and `TRANSLATION_API_URL/KEY/MODEL`.

### Contract snapshots (in `check`)
`tests/snapshots/contract.json`, compared by `tests/snapshots/test_contract_snapshots.py`:
- `command`: the payload Discord receives for each of the 23 commands (scenario `*`, item = command name, e.g. `translate`, `Translate`, `apikey`). A change here also makes the bot re-sync its slash commands.
- `prompt`: model-facing text (item = `constant|BATCH_PROMPT`-style names, or `render_prompt` with scenario `batch-en-plain`, `batch-en-glossary`, `single-ja-glossary-personality`).
- `store`: each store's `dump()` after loading `fixtures/data` (item = file name).
Approval: a line in `tasks/approved-changes/task-N.tsv`: `kind<TAB>scenario|*<TAB>exact item<TAB>decisions.md line`.
Only the orchestrator runs `scripts/update-snapshots.sh`, after the change merges.

### Findings format (bug hunts, tasks 6–9; input for `/wave`)
`tasks/findings/<AREA>.md` (AREA = `TX`, `ST`, `BT`, `CM`), one entry per finding:
```
## BH-<AREA>-<n>: <one-line title>
Severity:   crash | wrong-result | data-loss | security | abuse | ux | perf | cleanup
Where:      translatebot/<file>.py:<function>
Repro:      <pytest node id of the xfail test>, or exact steps if untestable offline
Expected:   <one line>     Actual: <one line>
Multi-server: yes | no     (yes = a setting or state leaks between guilds, or only one guild can be served)
Confidence: confirmed (failing test) | likely (read, not run) | suspicion
```
A test that shows a bug is marked `@pytest.mark.finding("BH-TX-3")` and
`@pytest.mark.xfail(strict=True, reason="BH-TX-3")`, so `check` stays PASS and the fix later turns XPASS into a
failure that forces the marker's removal. Tests that pass pin correct behaviour and carry no marker.

### Units
Durations are seconds (float) everywhere. Times: `time.time()` for persisted expiries and `time.monotonic()`
for in-process cooldowns; the original does both, so keep it. Text budgets are characters (`CHARS_PER_TOKEN = 4`).

### File ownership
| Task | Owns |
|---|---|
| Orchestrator | `translatebot/config.py`, `translatebot/__init__.py`, `translatebot/{stores,api,bot}/__init__.py`, `main.py`, `fixtures/`, `scripts/`, `tests/conftest.py`, `tests/helpers/`, `tests/snapshots/`, `tests/seams/`, `tests/diff/{side,run_scope,probes_core}.py`, `tests/test_smoke.py`, `pytest.ini`, `requirements*.txt`, `plan.md`, `CLAUDE.md`, `decisions.md`, `HANDOFF.md` |
| 1 | `translatebot/{text,prompts,cache,context}.py`, `translatebot/stores/{base,guild,usage}.py`, `tasks/findings/split-notes-task-1.md` |
| 2 | `translatebot/api/{parsing,keys,client}.py`, `translatebot/bot/{batching,embeds,core}.py`, `tasks/findings/split-notes-task-2.md` |
| 3 | `translatebot/commands/**`, `translatebot/app.py`, `tasks/findings/split-notes-task-3.md` |
| 4 | `tests/fakes/**`, `tests/flow/**` |
| 5 | `translatebot/_legacy.py` (deletes it), `tests/test_static.py` |
| 6–9 | `tests/hunt/<AREA>/**`, `tests/diff/probes_<area>.py`, `tasks/findings/<AREA>.md` |
| 10 | `tasks/proposals/multi-server.md` |

Every file has one owner. Nobody edits another task's files until that task is done. After that, the orchestrator may edit any file during merges and bugfixes.

### Single-source constants
All constants and settings stay where the module map puts them (most in `translatebot/config.py`). No copies.

### Errors and logging
Unchanged from the original: the `translate_bot` logger, configured once in `config.py`. Tests never assert on log
text unless they are about logging.

### Commands
- Runtime: Python 3.14.4, one shared virtualenv at the main checkout's `.venv` (discord.py 2.7.1, aiohttp 3.14, pytest 9, pytest-asyncio 1.5, pyflakes).
- Fresh worktree: `scripts/setup.sh` (symlinks `.venv` to the main checkout's; installs `requirements-dev.txt` when it changes).
- `scripts/check.sh [pytest args]`: all tests except `tests/seams` and `tests/diff`. Prints failures and a final `PASS`/`FAIL`; full output in `.check/last.txt`; lock `/tmp/translator-check.lock`. Subset: `scripts/check.sh tests/hunt/TX` or `scripts/check.sh -k parse`.
- `scripts/check-seams.sh`: orchestrator at each merge; output in `.check/seams.txt`.
- `scripts/check-scope.sh --label <name> [--base <ref>]`: baseline tag `baseline`. Writes `tasks/scope/<name>.txt` and never fails. The tag moves only with the user's explicit yes.
- `scripts/update-snapshots.sh`: orchestrator only.
- No build step and no server to wait for. **Agents never start the bot** (`.venv/bin/python main.py`): it logs into Discord with the live token in `.env`.
- Tests are offline: fixtures use the API URL `http://127.0.0.1:9` (closed port). A test that needs model replies uses task 4's local fake model server.

---

## Tasks

### Task 1: Split the foundation modules   [builder]
Depends on:  fixtures and stubs only
Owns:        translatebot/text.py, prompts.py, cache.py, context.py, stores/base.py, stores/guild.py, stores/usage.py
Accepts:     `git show baseline:main.py` (read-only)
Produces:    the seven modules with the real code; same names, same behaviour
Shared:      module map and `cfg` with tasks 2 and 3 (they import these modules; until merge they see the stubs).
Does:
- For each module in the module-map table, replace the stub with the baseline lines given there, extracted
  verbatim: `git show baseline:main.py | sed -n '<a>,<b>p'`. For `stores/base.py` the one allowed edit is
  `BASE_DIR / self.filename` → `config.DATA_DIR / self.filename`, plus `from translatebot import config`.
- Above the code: a one-line docstring and the imports the code needs. Stdlib/third-party imports are copied from
  baseline lines 9–31, and names from earlier modules are imported per `tests/seams/module_map.json`.
  `.venv/bin/python -m pyflakes <file>` must print nothing.
Does NOT:    edit code lines; touch any file outside Owns; import `translatebot._legacy`.
Tools:       sed or a short Python script for the extraction (never retype code); pyflakes for imports.
Done-check:  `scripts/check.sh` PASS; `scripts/check-scope.sh --label task-1` → `UNCHANGED`;
             `grep -L _legacy` lists all seven files (none imports it).

### Task 2: Split the API and bot modules   [builder]
Depends on:  fixtures and stubs only
Owns:        translatebot/api/parsing.py, api/keys.py, api/client.py, bot/batching.py, bot/embeds.py, bot/core.py
Accepts:     `git show baseline:main.py`
Produces:    the six modules with the real code
Shared:      module map and `cfg` with tasks 1 and 3; `TranslateBot` attribute names (seam `test_bot_store_attributes`)
             with task 3.
Does:        same procedure as task 1, using the line ranges in the module-map table. `bot/core.py` stays one file
             (`TranslateBot`, 461 lines; no mixins).
Does NOT:    edit code lines; split `TranslateBot`; touch files outside Owns.
Tools:       as task 1.
Done-check:  `scripts/check.sh` PASS; `scripts/check-scope.sh --label task-2` → `UNCHANGED`; no file imports `_legacy`.

### Task 3: Split the commands   [owner]
Depends on:  fixtures and stubs only
Owns:        translatebot/commands/{__init__,helpers,admin,apikey,ask,moderation,glossary,translate}.py, translatebot/app.py
Accepts:     `git show baseline:main.py` lines 1867–2647
Produces:    `register_commands(bot)` in `commands/__init__.py`, calling each group's `register(bot)` in the order of the
             command-groups table; `helpers.py`; `app.main()`
Shared:      module map, `cfg` and `TranslateBot` attributes with tasks 1–2; the tree's error handler (single slot) lives
             in admin.py only.
Does:
- Move each command function and its decorators verbatim into its group file, inside `def register(bot)`, at the
  same 4-space indentation. Nested helpers go with the commands that use them (see the table).
- Check every closure: a nested function may use only `bot` and module-level names. If a helper is shared across
  groups, stop and log a `question` instead of duplicating it.
Does NOT:    change command names, descriptions, options, permissions, checks or reply text (the command snapshot pins them).
Tools:       pyflakes for undefined names.
Done-check:  `scripts/check.sh` PASS (includes the command snapshot); `scripts/check-scope.sh --label task-3` → `UNCHANGED`;
             largest file in `translatebot/commands/` is under 250 lines.

### Task 4: Offline Discord fakes and flow harness   [owner]
Depends on:  fixtures and stubs only (builds against the stubs; must keep working after the merge)
Owns:        tests/fakes/**, tests/flow/**
Accepts:     the bot built by the `make_bot` fixture in `tests/conftest.py`
Produces:
- `tests/fakes/`: fake `Guild`, text `Channel` and `Thread`, `Member`/`User`, `Message` (with `reply`, `add_reaction`,
  embeds, `jump_url`, `created_at`), `Interaction` (with `response.send_message`, `response.defer`, `followup.send`,
  and permissions recording what was sent), plus `channel.history()`. They must be duck-typed closely enough for the
  real code paths. Where the code does `isinstance(x, discord.abc.Messageable)` and similar, the fake must pass;
  document how.
- A local fake model server (aiohttp on 127.0.0.1, random port), as a pytest fixture `fake_model`. It serves
  OpenAI-style `/v1/chat/completions` with scripted replies (text, status code, `Retry-After`), records each request
  body, and points `bot.keys` at itself.
- Helpers to call a slash command's callback directly with a fake interaction, and to feed `on_message` /
  `on_raw_reaction_add` events.
- `tests/fakes/README.md`: the fakes' API, in under 60 lines; the hunters read only this.
- `tests/flow/`: at least five tests proving the harness end to end. A foreign message in an activated guild gets
  translated and posted; `/translate` with typed text answers ephemerally; `/glossaryadd` persists to `data_dir`;
  a 429 from the fake model triggers the key cooldown; `/status` in a non-activated guild.
Does NOT:    patch translatebot internals (use public seams: data_dir, keys, fake HTTP); touch any real network.
Tools:       pytest-asyncio; aiohttp.web for the fake server.
Done-check:  `scripts/check.sh tests/flow` PASS. Running it twice in a row also passes (no leaked state).

### Task 5: Remove the temporary legacy module   [builder]
Depends on:  1, 2, 3 (merged)
Owns:        translatebot/_legacy.py (delete), tests/test_static.py
Does:        `git rm translatebot/_legacy.py`; in `tests/test_static.py` delete the `SKIP` entry for it (leave `SKIP = set()`).
Does NOT:    edit anything else.
Done-check:  `grep -rn _legacy translatebot tests` prints nothing; `scripts/check.sh` PASS; `scripts/check-scope.sh --label task-5` → `UNCHANGED`.

### Tasks 6–9: Bug hunts   [owner]
One task per area. All four share this entry; only the scope line differs.

| Task | AREA | Reads (scope) | Model |
|---|---|---|---|
| 6 | TX | `text.py`, `prompts.py`, `config.py`, `api/parsing.py` (detection, prompt rendering, settings parsing, model-reply parsing, budgets) | sonnet |
| 7 | ST | `stores/*`, `cache.py`, `api/keys.py`, `context.py` (persistence, atomic writes, expiry, cache staleness, context trimming) | sonnet |
| 8 | BT | `bot/*`, `api/client.py` (batching windows, queue/dispatch, key rotation and cooldowns, reactions, edits/deletes, posting, background tasks, shutdown) | opus |
| 9 | CM | `commands/*`, `app.py` (permission checks, owner/admin/mod gates, password flow and cooldown, range translation, /ask quota/history, error handler, user-facing text) | opus |

Depends on:  1–4 (merged; hunters read the real modules and use the fakes)
Owns:        `tests/hunt/<AREA>/**`, `tests/diff/probes_<area-lowercase>.py`, `tasks/findings/<AREA>.md`
Accepts:     the merged package; `tests/fakes/README.md`; `tasks/findings/split-notes-task-*.md` (pick up notes in your area)
Produces:    findings in the Findings format; tests in `tests/hunt/<AREA>/` (passing tests pin correct behaviour,
             xfail-strict tests show each confirmed bug); extra differential probes for your area's functions.
Shared:      `tests/conftest.py` fixtures (read-only); the `probes_*.py` glob in check-scope (own file only).
Does:
- Read every function in scope and ask what input, ordering, timing, permission or Discord edge case breaks it.
  Look for crashes, wrong results, data loss, abuse/security holes, and state that leaks between guilds.
- Confirm by test wherever it can be done offline; otherwise record exact steps and `Confidence: likely`.
- Stop at about 25 findings, or once every function in scope has been read. Rank `tasks/findings/<AREA>.md`
  most severe first.
Does NOT:    edit any file under `translatebot/` (no fixes, not even one-liners); call the real API or Discord.
Done-check:  `scripts/check.sh tests/hunt/<AREA>` PASS; every `finding` marker's id appears in the findings file and vice versa.

### Task 10: Multi-server design spike   [owner]
Model:       opus
Depends on:  1–3 (merged)
Owns:        tasks/proposals/multi-server.md
Accepts:     the merged package; the user's goal: "runnable in multiple servers", i.e. one bot process serving many
             Discord guilds, each with its own configuration, none affecting another.
Produces:    a contract proposal for per-guild configuration, time box 2 hours:
- Inventory of every process-global that behaves per-server in practice, with file:line: the 16 `SETTINGS`
  (`TARGET_LANGUAGE`, `OUTPUT_MODE`, `TRANSLATIONS_CHANNEL_ID`, `LOG_CHANNEL_ID`, `FORCE_TRANSLATE_EMOJI`, …),
  `WATCHED_CHANNEL_IDS`, `IGNORED_USER_IDS`, `bot.revision` and the cache key, the `/ask` daily quota and history,
  range queue and cooldowns, and the password cooldown. For each: per-guild, global, or both (global default plus
  guild override).
- Proposed contracts (v2): store file and shape (e.g. `guild_config.json`), resolution order, the accessor signature
  every caller uses (e.g. `settings_for(guild_id) -> GuildSettings`), who may change what (server admins vs bot
  owner), what `/config` looks like per guild, migration of today's `.env` values, and every contract snapshot that
  would change.
- A task split for the implementation with file ownership and batches, plus risks.
- Questions only the user can answer (e.g. whether "multiple servers" also means several bot processes or hosts).
Does NOT:    write code.
Done-check:  the proposal exists, cites file:line for each global, and its task split has disjoint Owns lines.

---

## Fixtures and stubs
- `fixtures/data/*.json`: one file per store, in the exact Data shapes above. Guilds 111 and 222 are both
  activated. 111 has channel overrides, a glossary, opt-outs, a lock and mutes (one indefinite, one expiring 2100-01-01).
  222 has auto-translate off with one channel on. Owner user 100; users 201–205. Two API keys pointing at the closed port
  `127.0.0.1:9`. Used by `tests/conftest.py` (the session copy, and the per-test `data_dir` copy) and by check-scope.
- `fixtures/env.test`: token, password and owner for tests; all settings at their defaults.
- `fixtures/golden/`: frozen copies of both, for tests with hand-computed numbers. Nothing regenerates it.
- Stubs: every module in the module map except `config.py` is a stub re-exporting from `translatebot/_legacy.py`,
  which is the original minus its config section and imports `translatebot.config`, so there is one `cfg` even
  in mixed states. Tasks 1–3 replace the stubs; task 5 deletes `_legacy.py`.
- `tests/conftest.py`: scrubs the bot's env vars, points `TRANSLATOR_ENV_FILE`/`TRANSLATOR_DATA_DIR` at temp
  copies, loads config, restores `cfg` after every test; fixtures `data_dir`, `make_bot`.

## Seam checks (`tests/seams/test_seams.py`)
- `test_module_map`: every name at its mapped module (tasks 1–3 ↔ every consumer).
- `test_single_config_objects`: one `cfg`, `logger`, `SETTINGS` across modules (all tasks).
- `test_stores_read_data_dir_at_construction`: the `DATA_DIR` contract (task 1 ↔ tests and task 4).
- `test_entrypoint_and_registration`: `main.py` → `app.main`, `register_commands(bot)` registers all 23 (task 3 ↔ orchestrator).
- `test_bot_store_attributes`: `TranslateBot` attributes the commands use (task 2 ↔ task 3).

## Batches
- **Batch 1: tasks 1, 2, 3, 4 in parallel.** Disjoint files. Each splitter builds against the stubs of the others,
  and the stubs share the one real `config.py`, so mixed states are consistent. Merge order 1 → 2 → 3 → 4, with
  `check`, `check-seams` and `check-scope` after each merge (it must stay `UNCHANGED`).
- **Batch 2: tasks 5, 6, 7, 8, 9, 10 in parallel.** Task 5 touches only `_legacy.py` and one test file. The hunters
  touch only their own test and findings files. Task 10 writes one document.
- **After batch 2 (stop for the user):** findings triage and the multi-server proposal. My recommendation:
  `/wave` 1 fixes the confirmed crash, data-loss and security findings first; findings marked `Multi-server: yes`
  fold into the multi-server work; the approved proposal becomes contract v2, and its tasks are added here.

## Risks
- **The split silently changes behaviour** (an import that captures a value instead of the shared object, or a
  closure that loses a name). Mitigation: pyflakes-clean gate, module-map and single-object seams, contract
  snapshots, and `check-scope` against `baseline` (verified: a planted one-character change is caught and localised).
- **Commands closures** (`run_translate`, `translate_range`, `key_name_autocomplete`, `apikey_group`) split from their
  users. Mitigation: the group table keeps them together; task 3 is `[owner]`.
- **Slash-command re-sync:** any change to a command payload makes the live bot re-sync on its next start. The command snapshot catches it.
- **Live secrets:** `.env` and `data/api_keys.json` hold a real token and keys. They are git-ignored, and agents never start the bot.
- **Hunter noise:** hunters can report false positives. Mitigation: confidence field, xfail tests as proof, and triage with the user before `/wave`.
- **Fakes drift from discord.py:** the fakes may not behave like the real library. Mitigation: task 4 proves them with end-to-end flow tests through the real code paths; hunters report a gap in the fakes as a note, not as a bug in the bot.
