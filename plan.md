# Plan: translator — restructure for bug-review waves, then multi-server

Goal: turn the single-file Discord translation bot (git tag `baseline`, 2,651-line `main.py`) into a
`translatebot/` package of small modules **without changing behaviour**. Give it an offline test harness, clean
it up for readability (deletions and behaviour changes only with the user's approval), hunt for bugs area by area to
feed `/wave`, and design per-server (multi-guild) configuration for approval.

## Contracts (version 2.3)
Version 2.3 (2026-12-28, decisions.md W5-D12): `post_locks.json` gains `auto` (task 49).
Version 2.2 (2026-12-24, decisions.md W5 lines): new command `/postlock`, new store `post_locks.json` and module `bot/post_lock.py` (task 48).
Version 2.1 (2026-12-21, decisions.md W4 lines): `stats.json` and `ask_config.json` gain optional counters; new command `/askusage` (task 46).
Version 2.0 (2026-12-17, decisions.md "Contract v2 approved" line): the multi-server contract under Tasks, "Multi-server build", is part of this section.
Version 1.1 (2026-12-15, decisions.md W4 lines): `auto_translate.json` gains `excluded`; `/autotranslate` gains `exclude` (task 24).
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
| `commands/ask.py` | `/ask`, `/asksystem`, `/askreset`, `/askallow`, `/askaccess`, `/askusage` |
| `commands/moderation.py` | `/autotranslate`, `/translatemute`, `/translatelock`, `/translateunmute`, `/notme`, `/notmelist` |
| `commands/glossary.py` | `/glossaryadd`, `/glossaryremove`, `/glossarylist` |
| `commands/stats.py` | `/stats` (moved out of glossary.py, CL-DC-11) |
| `commands/postlock.py` | `/postlock` and its panel (task 48) |
| `commands/translate.py` | the `Translate` context menu, `run_translate`, `/translate`, `/translateto`, `/translaterange`, `translate_range` |

### Import rules
- Absolute imports only: `from translatebot.text import _truncate`. Private names keep their underscore and are
  imported across modules where the original used them.
- Layering (no cycles). A module imports only from modules earlier in this list:
  config → text → prompts → cache → stores.base → stores.guild, stores.usage → context → api.parsing →
  api.keys → api.client → bot.batching → bot.embeds → bot.post_lock → bot.core → commands.helpers → commands.* → app.
- One `cfg`, one `logger`, one `SETTINGS`: import the objects from `translatebot.config`. Never rebind a module
  global at runtime (the original never does; verified, there are no `global` statements).
- `main.py` at the repo root is only `from translatebot.app import main`. `python main.py` starts the bot.

### Data shapes (runtime state, `data/*.json`; exact examples in `fixtures/data/`)
| File | Shape |
|---|---|
| `authorized_servers.json` | `{"authorized_guild_ids": [int]}` |
| `auto_translate.json` | `{"<guild>": {"enabled": bool, "channels": {"<channel>": bool}, "excluded": [int channel id]}}`; `excluded` (from v1.1) is written sorted, always present, and read as `[]` when missing |
| `translate_mute.json` | `{"<guild>": {"<user>": float unix-expiry \| null (indefinite)}}` |
| `glossary.json` | `{"<guild>": [str]}` |
| `notme.json` | `{"opted_out": {"<guild>": [int]}, "locked_users": {"<guild>": [int]}}` |
| `stats.json` | `{"<guild>": {"total": int, "by_language": {str: int}, "since": str \| null, "api_calls": int, "cache_hits": int}}`; from v2.1 also `"api_calls_day": str (UTC date), "api_calls_today": int, "not_needed": int`, each optional |
| `command_sync.json` | `{"fingerprint": str}` |
| `ask_config.json` | `{"system_prompt": str, "allowed_user_ids": [int], "access_enabled": bool, "usage_day": str, "usage_count": int}` (+ task 16's keys); from task 30: `usage_counts: {"<user>": int}` and `daily_limits: {"<user>": int}` replace `usage_count`; from v2.1 also `total_counts: {"<user>": int}` and `total_since: str (UTC date)` |
| `guild_config.json` (v2, task 26) | `{"migrated_env": bool, "guilds": {"<guild>": {"<SETTING>": str raw value}}}` (tasks/proposals/multi-server.md 3.2) |
| `post_locks.json` (v2.3, task 49) | `{"<guild>": {"forums": [int forum id], "auto": [int forum id, each also in forums], "posts": {"<post>": {"forum": int, "locked": bool, "users": [int], "roles": [int], "notice": int message id \| null}}}}` |
| `api_keys.json` | `{"keys": [{"name": str, "url": str, "api_key": str, "model": str, "interval": float}]}` |

IDs are Discord snowflakes. JSON keys are strings and in-memory keys are ints. `.env` holds the settings in
`SETTINGS` plus `DISCORD_BOT_TOKEN`, `MASTER_PASSWORD`, `OWNER_USER_ID` and `TRANSLATION_API_URL/KEY/MODEL`.

### Contract snapshots (in `check`)
`tests/snapshots/contract.json`, compared by `tests/snapshots/test_contract_snapshots.py`. Each entry is keyed
`<scenario>|<item>`:
- `command`: the payload Discord receives for each of the 14 top-level commands (23 before the menu rework, decisions.md 23–26). Scenario `*`, item = command name (`translate`, `Translate`, `apikey`, …). A change here also makes the bot re-sync its slash commands.
- `prompt`: model-facing text. Constants: scenario `constant`, item = the constant's name (`BATCH_PROMPT`, `SINGLE_PROMPT`, `PERSONALITY_SETTING`, `GLOSSARY_SETTING`, `DEFAULT_ASK_SYSTEM_PROMPT`). Rendered: item `render_prompt`, scenario `batch-en-plain`, `batch-en-glossary` or `single-ja-glossary-personality`.
- `store`: each store's `dump()` after loading `fixtures/data`. Scenario `*`, item = file name.

Approval: a line in `tasks/approved-changes/task-N.tsv`: `kind<TAB>scenario or *<TAB>exact item<TAB>decisions.md line`.
- Matching is exact, never by substring.
- Column 4 must be a whole line of `decisions.md`.
- An approval that no longer matches a difference fails as stale.
- Only the orchestrator runs `scripts/update-snapshots.sh`, after the change merges. It rewrites the snapshot and archives the rows to `tasks/approved-changes/applied/`.

### Behaviour-preserving (used by the split, cleanup and hunts)
A change preserves behaviour when all of these stay identical for every input and state:
- what is sent to Discord (messages, embeds, ephemeral flags, reactions, command payloads) and to the model API;
- what is written to `data/` and `.env`;
- return values and raised exception types;
- the order of side effects (awaits, saves, sends) and every interval, cooldown, limit and default;
- log messages.

Renaming locals, extracting helpers in the same file, flattening nesting, early returns, comments, docstrings and
type hints are fine. Deleting code is never "behaviour-preserving" for this plan's purposes, even when it is unused:
it needs approval (see Cleanup proposals).

### Cleanup proposals (tasks 6–9; the user approves each before it is applied)
`tasks/proposals/cleanup-<AREA>.md`, one entry each:
```
## CL-<AREA>-<n>: <one-line title>
Kind:       delete-unused | behaviour-change | suspected-bug | contract (rename/move a module-map name, split a class) | cross-area
Where:      translatebot/<file>.py:<function or Class.method>
Evidence:   for delete-unused: the grep showing no caller (and the find-unused line); otherwise what changes and who would notice
Change:     <what exactly would be done>
Risk:       <what could break>
Status:     proposed | approved (<decisions.md line>) | rejected (<decisions.md line>)
```
Flow:
1. The owner logs one `question` naming its open CL ids and finishes all behaviour-preserving work.
2. The orchestrator puts every area's proposals to the user in one message. **Silence approves nothing here.**
3. The same owner, resumed, applies the approved ones as separate commits. Each comes with a test of the new
   behaviour and, if a snapshot changes, an approval row.
4. Rejected proposals stay in the file, marked rejected.

`suspected-bug` entries are not fixed in cleanup; the bug hunt of that area picks them up.

### Findings format (bug hunts, tasks 10–13; input for `/wave`)
`tasks/findings/<AREA>.md` (AREA = `TX`, `ST`, `BT`, `CM`), most severe first, one entry per finding:
```
## BH-<AREA>-<n>: <one-line title>
Severity:   crash | wrong-result | data-loss | security | abuse | ux | perf | cleanup
Where:      translatebot/<file>.py:<function or Class.method>
Cause:      <the root cause in one line, e.g. "cache key ignores guild id">
Related:    <other BH / CL ids with the same cause, or none>
Repro:      <pytest node id of the xfail test>, or exact steps if untestable offline
Expected:   <one line>     Actual: <one line>
Multi-server: yes | no     (yes = a setting or state leaks between guilds, or only one guild can be served)
Confidence: confirmed (failing test) | likely (read, not run) | suspicion
```
- **Area rule:** a finding belongs to the area whose scope contains its `Where`. If you find a bug outside
  your scope, add one line to your file's `## Seen in other areas` section. The owning hunter decides.
- Every `confirmed` finding has a test, and every test marker has an entry. The test is marked
  `@pytest.mark.finding("BH-TX-3")` and `@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-3")`.
  This keeps `check` PASS, and a fix later turns XPASS into a failure that forces the marker's removal. Leave out
  `raises=` only when the bug *is* an exception (and then name that exception).
- Fakes that cannot model something go in a `## Fake gaps` section at the end of the file. They are not bugs in the bot.
- Tests that pass pin correct behaviour and carry no marker.

### Test harness (orchestrator-owned contract for every test-writing task)
- `tests/conftest.py`:
  - scrubs the bot's environment variables;
  - points `TRANSLATOR_ENV_FILE`/`TRANSLATOR_DATA_DIR` at temp copies and imports the whole package up front;
  - gives every test a private `ENV_FILE` copy (autouse) and restores `cfg` after each test.
- Fixtures: `data_dir` (private copy of `fixtures/data`), `make_bot()` (offline bot with every command registered),
  and `set_constant(name, value)`. Modules import constants by value, so `set_constant` patches every copy.
- Task 4's shared fixtures live in `tests/fakes/fixtures.py`. The conftest star-imports them, so they are visible
  in every test folder.
- pytest runs in `--import-mode=importlib`, so the same test file name can exist in two folders. Shared code is
  imported as `fakes`, `helpers` or `snapshots` (`tests/` is on `sys.path`).
- Probes for `check-scope` go in `tests/diff/probes_<name>.py`. Area keys are `<file>:<function>`; hunters and
  cleaners add a suffix (`[tx]`, `[pin-st]`). A duplicate area key makes the harness fail loudly.

### Units
Durations are seconds (float) everywhere. Times: `time.time()` for persisted expiries and `time.monotonic()`
for in-process cooldowns; the original does both, so keep it. Text budgets are characters (`CHARS_PER_TOKEN = 4`).

### File ownership
| Task | Owns |
|---|---|
| Orchestrator | `translatebot/config.py` (until batch 2), `translatebot/__init__.py`, `translatebot/{stores,api,bot}/__init__.py`, `main.py`, `fixtures/`, `scripts/`, `tests/conftest.py`, `tests/helpers/`, `tests/snapshots/`, `tests/seams/`, `tests/diff/{side,run_scope,probes_core}.py`, `tests/test_smoke.py`, `pytest.ini`, `requirements*.txt`, `plan.md`, `CLAUDE.md`, `decisions.md`, `HANDOFF.md`, `tasks/log.tsv` |
| 1 | `translatebot/{text,prompts,cache,context}.py`, `translatebot/stores/{base,guild,usage}.py`, `tasks/findings/split-notes-task-1.md` |
| 2 | `translatebot/api/{parsing,keys,client}.py`, `translatebot/bot/{batching,embeds,core}.py`, `tasks/findings/split-notes-task-2.md` |
| 3 | `translatebot/commands/**`, `translatebot/app.py`, `tasks/findings/split-notes-task-3.md` |
| 4 | `tests/fakes/**` (replacing the kickoff stubs `__init__.py`, `fixtures.py`), `tests/flow/**` |
| 5 | `translatebot/_legacy.py` (deletes it), `tests/test_static.py` |
| 6 (cleanup TX) | `translatebot/{config,text,prompts}.py`, `translatebot/api/parsing.py`, `tests/pin/TX/**`, `tests/diff/probes_pin_tx.py`, `tasks/proposals/cleanup-TX.md` |
| 7 (cleanup ST) | `translatebot/stores/{base,guild,usage}.py`, `translatebot/{cache,context}.py`, `translatebot/api/keys.py`, `tests/pin/ST/**`, `tests/diff/probes_pin_st.py`, `tasks/proposals/cleanup-ST.md` |
| 8 (cleanup BT) | `translatebot/bot/{batching,embeds,core}.py`, `translatebot/api/client.py`, `tests/pin/BT/**`, `tests/diff/probes_pin_bt.py`, `tasks/proposals/cleanup-BT.md` |
| 9 (cleanup CM) | `translatebot/commands/**`, `translatebot/app.py`, `tests/pin/CM/**`, `tests/diff/probes_pin_cm.py`, `tasks/proposals/cleanup-CM.md` |
| 10–13 (hunts) | `tests/hunt/<AREA>/**`, `tests/diff/probes_<area>.py`, `tasks/findings/<AREA>.md` |
| 14 | `tasks/proposals/multi-server.md` |

Every file has one owner. Nobody edits another task's files until that task is done. After that, the orchestrator
may edit any file during merges and bugfixes. `tasks/log.tsv` is written by every agent through `scripts/log.sh`
(always into the main checkout). Agents never commit it; the orchestrator commits it before each merge.

### Single-source constants
All constants and settings stay where the module map puts them (most in `translatebot/config.py`). No copies.
New top-level names added by cleanup are listed in the owner's report; the orchestrator adds them to
`tests/seams/module_map.json` at merge.

### Errors and logging
Unchanged from the original: the `translate_bot` logger, configured once in `config.py`. Tests never assert on log
text unless they are about logging.

### Commands
- Runtime: Python 3.14.4, one shared virtualenv at the main checkout's `.venv` (discord.py 2.7.1, aiohttp 3.14, pytest 9, pytest-asyncio 1.5, pyflakes, vulture).
- Fresh worktree: `scripts/setup.sh` (symlinks `.venv` to the main checkout's; installs `requirements-dev.txt` when it changes).
- `scripts/check.sh [pytest args]`: all tests except `tests/seams` and `tests/diff`. Prints failures and a final `PASS`/`FAIL`; full output in `.check/last.txt`; lock `/tmp/translator-check.lock`. Subset: `scripts/check.sh tests/hunt/TX` or `scripts/check.sh -k parse`.
- `scripts/check-seams.sh`: output in `.check/seams.txt`. Split tasks run it as part of their done-check, and the orchestrator runs it at every merge.
- `scripts/check-scope.sh --label <name> [--base <ref>]`: the baseline tag is `baseline`. Writes `tasks/scope/<name>.txt` and never fails. The orchestrator moves the tag itself after each merge, once every changed area is explained (run-loop step 5.6).
- `.venv/bin/python scripts/check-verbatim.py [module …]`: split proof. Each module must equal its baseline lines,
  apart from the docstring and imports; command groups are compared as concatenated `register()` bodies. Valid
  only until cleanup starts.
- `scripts/find-unused.sh [path]`: dead-code candidates (vulture, with Discord entry points filtered out). Candidates only; confirm by grep.
- `scripts/update-snapshots.sh`: orchestrator only.
- No build step and no server to wait for. **Agents never start the bot** (`.venv/bin/python main.py`): it logs into Discord with the live token in `.env`.
- Tests are offline: fixtures use the API URL `http://127.0.0.1:9` (closed port). A test that needs model replies uses task 4's local fake model server.

---

## Tasks

### Task 1: Split the foundation modules   [builder]
Depends on:  fixtures and stubs only
Owns:        translatebot/text.py, prompts.py, cache.py, context.py, stores/base.py, stores/guild.py, stores/usage.py,
             tasks/findings/split-notes-task-1.md
Accepts:     `git show baseline:main.py` (read-only)
Produces:    the seven modules with the real code; same names, same behaviour
Shared:      module map and `cfg` with tasks 2 and 3 (they import these modules; until merge they see the stubs).
Does:
- Overwrite each file completely (the stub goes, `__all__` included). Layout, top to bottom:
  1. a one-line docstring;
  2. a blank line;
  3. stdlib imports, then third-party, then `translatebot.*`, each group in the order the names appear in baseline
     lines 9–31;
  4. two blank lines;
  5. the code: `git show baseline:main.py | sed -n '<a>,<b>p'`, with `<a>,<b>` from the module-map table, pasted
     unchanged, blank lines included.
- `stores/base.py`: the one allowed edit is `BASE_DIR / self.filename` → `config.DATA_DIR / self.filename`, with
  `from translatebot import config` in the imports.
- Imports: exactly the names the code uses. Names from earlier modules come per `tests/seams/module_map.json`.
  `.venv/bin/python -m pyflakes <file>` must print nothing.
- Anything that looks wrong: one line in `tasks/findings/split-notes-task-1.md`. Never fix it.
Does NOT:    edit code lines; touch any file outside Owns; import `translatebot._legacy`.
Tools:       sed or a short Python script for the extraction (never retype code); pyflakes for imports.
Done-check:  `.venv/bin/python scripts/check-verbatim.py translatebot.text translatebot.prompts translatebot.cache translatebot.context translatebot.stores.base translatebot.stores.guild translatebot.stores.usage` → PASS with all seven `OK`;
             `scripts/check.sh` PASS; `scripts/check-seams.sh` PASS; `scripts/check-scope.sh --label task-1` → `UNCHANGED`.

### Task 2: Split the API and bot modules   [builder]
Depends on:  fixtures and stubs only
Owns:        translatebot/api/parsing.py, api/keys.py, api/client.py, bot/batching.py, bot/embeds.py, bot/core.py,
             tasks/findings/split-notes-task-2.md
Accepts:     `git show baseline:main.py`
Produces:    the six modules with the real code
Shared:      module map and `cfg` with tasks 1 and 3; `TranslateBot` attribute names (seam `test_bot_store_attributes`) with task 3.
Does:        exactly task 1's procedure and file layout, with the line ranges in the module-map table. `bot/core.py`
             stays one file (`TranslateBot`, 461 lines).
Does NOT:    edit code lines; split `TranslateBot`; touch files outside Owns.
Tools:       as task 1.
Done-check:  `.venv/bin/python scripts/check-verbatim.py translatebot.api.parsing translatebot.api.keys translatebot.api.client translatebot.bot.batching translatebot.bot.embeds translatebot.bot.core` → all `OK`, PASS;
             `scripts/check.sh` PASS; `scripts/check-seams.sh` PASS; `scripts/check-scope.sh --label task-2` → `UNCHANGED`.

### Task 3: Split the commands   [owner]
Model:       sonnet
Depends on:  fixtures and stubs only
Owns:        translatebot/commands/{__init__,helpers,admin,apikey,ask,moderation,glossary,translate}.py, translatebot/app.py,
             tasks/findings/split-notes-task-3.md
Accepts:     `git show baseline:main.py` lines 1867–2647
Produces:
- `helpers.py` (baseline 1867–1969), using task 1's file layout.
- Six group files. Each has a top-level `def register(bot: TranslateBot) -> None:` whose body is these baseline
  lines, unchanged at their original 4-space indentation, section comments included:
  - admin: 1978–2071
  - apikey: 2072–2142
  - ask: 2144–2270
  - moderation: 2271–2372
  - glossary: 2374–2429
  - translate: 2431–2636
- `commands/__init__.py`: `register_commands(bot: TranslateBot) -> None` calls admin, apikey, ask, moderation,
  glossary and translate `.register(bot)`, in that order.
- `app.py`: `main()` (baseline 2639–2647).
Shared:      module map, `cfg` and `TranslateBot` attributes with tasks 1–2. The tree's error handler (single slot) lives in admin.py only.
Does:        check every closure. A nested function may use only `bot` and module-level names. If anything is shared
             across groups, stop and log a `question` instead of duplicating it.
Does NOT:    change command names, descriptions, options, permissions, checks or reply text (the command snapshot pins them); fix anything.
Tools:       pyflakes for undefined names; check-verbatim.
Done-check:  `.venv/bin/python scripts/check-verbatim.py translatebot.commands.helpers translatebot.commands translatebot.app` → all `OK`, PASS;
             `scripts/check.sh` PASS (includes the command snapshot); `scripts/check-seams.sh` PASS;
             `scripts/check-scope.sh --label task-3` → `UNCHANGED`; every file in `translatebot/commands/` under 250 lines.

### Task 4: Offline Discord fakes and flow harness   [owner]
Model:       opus
Depends on:  fixtures and stubs only (builds against the stubs; must keep working after the merge)
Owns:        tests/fakes/**, tests/flow/**
Accepts:     the bot built by the `make_bot` fixture in `tests/conftest.py`
Produces:
- `tests/fakes/`: fakes for `Guild`, text `Channel` and `Thread`, `Member`/`User`, `Message` (`reply`,
  `add_reaction`, embeds, `jump_url`, `created_at`) and `Interaction` (`response.send_message`, `response.defer`,
  `followup.send`, permissions), plus `channel.history()`. They record what was sent.
  - They must pass the `isinstance` checks the real code makes (`discord.abc.Messageable`, `discord.Member`,
    `discord.Thread`, …). Grep for every `isinstance` in the package and document how each one is satisfied.
- A local fake model server, as the pytest fixture `fake_model`, defined in `tests/fakes/fixtures.py` with every
  other shared fixture.
  - aiohttp on 127.0.0.1, random port.
  - Serves OpenAI-style `/v1/chat/completions` with scripted replies (text, status code, `Retry-After`).
  - Records each request body and points `bot.keys` at itself.
- Helpers that call a slash command's callback directly with a fake interaction, and that feed `on_message` /
  `on_raw_reaction_add` events.
- `tests/fakes/README.md`: the fakes' API, under 60 lines. The cleaners and hunters read only this.
- `tests/flow/`: at least five end-to-end tests:
  - a foreign message in an activated guild gets translated and posted;
  - `/translate` with typed text answers ephemerally;
  - `/glossaryadd` persists to `data_dir`;
  - a 429 from the fake model triggers the key cooldown;
  - `/status` in a non-activated guild.
Does NOT:    patch translatebot internals (use public seams: data_dir, keys, fake HTTP); touch any real network.
Tools:       pytest-asyncio; aiohttp.web for the fake server.
Done-check:  `scripts/check.sh tests/flow` PASS. Running it twice in a row also passes (no leaked state).

### Task 5: Remove the temporary legacy module   [builder]
Depends on:  1, 2, 3 (merged)
Owns:        translatebot/_legacy.py (delete), tests/test_static.py
Does:        `git rm translatebot/_legacy.py`; in `tests/test_static.py` replace the `SKIP = {...}` line with `SKIP = set()`.
Does NOT:    edit anything else.
Done-check:  `git grep -n _legacy -- translatebot tests/test_static.py` prints nothing; `scripts/check.sh` PASS;
             `scripts/check-seams.sh` PASS; `scripts/check-scope.sh --label task-5` → `UNCHANGED`.

### Tasks 6–9: Readability cleanup   [owner]
One task per area. All four share this entry; only the scope differs.

| Task | AREA | Owns (code) | Model |
|---|---|---|---|
| 6 | TX | `config.py`, `text.py`, `prompts.py`, `api/parsing.py` | sonnet |
| 7 | ST | `stores/*`, `cache.py`, `context.py`, `api/keys.py` | sonnet |
| 8 | BT | `bot/*`, `api/client.py` | opus |
| 9 | CM | `commands/*`, `app.py` | opus |

Depends on:  1–4 (merged)
Owns:        the code files above, plus `tests/pin/<AREA>/**`, `tests/diff/probes_pin_<area>.py`, `tasks/proposals/cleanup-<AREA>.md`
Accepts:     the merged package; `tests/fakes/README.md`; `tasks/findings/split-notes-*.md` (notes for your area)
Produces:    code a newcomer can read top to bottom, with identical behaviour; a proposals file for everything that
             would change behaviour or delete code.
Shared:      module map (new top-level helpers are listed in your report); other areas' code is read-only. A
             duplicate across areas is a `cross-area` proposal.
Does:
1. **Pin first, as its own commit.** Write characterization tests in `tests/pin/<AREA>/` for every function you
   will touch. They describe current behaviour, odd results included. Add differential probes in
   `probes_pin_<area>.py` for anything pure. Both must pass before you change a line.
2. **Behaviour-preserving cleanup** (contract "Behaviour-preserving"):
   - long functions (more than about 60 lines) split into named helpers in the same file;
   - nesting deeper than 3 levels flattened, using early returns;
   - repeated logic within your files folded into one helper;
   - unclear local names renamed;
   - short docstrings on public functions, and comments that explain *why*, not what.
   Keep each commit to one kind of change.
3. **Propose, don't apply:**
   - unused code: `scripts/find-unused.sh`, confirmed by `git grep`;
   - anything that would change behaviour or a contract;
   - suspected bugs.
   Each goes in `tasks/proposals/cleanup-<AREA>.md` (format: Cleanup proposals). Then log one `question` listing the ids.
4. After the user's answer (relayed by the orchestrator), apply the approved proposals one commit each, with a test
   for the new behaviour.
Does NOT:    delete or change behaviour without approval; edit files outside Owns; touch `.env`/`data/`; rename or move a module-map name without approval.
Tools:       pyflakes, `scripts/find-unused.sh`, `git grep`, the fakes.
Done-check:  `scripts/check.sh` PASS (pins, flow, snapshots); `scripts/check-scope.sh --label task-N` → `UNCHANGED`
             before approved proposals, and afterwards only areas named in approved proposals; no function in Owns
             longer than about 60 lines unless the report says why.

### Tasks 10–13: Bug hunts   [owner]
One task per area. All four share this entry; only the scope line differs.

| Task | AREA | Reads (scope) | Model |
|---|---|---|---|
| 10 | TX | `config.py`, `text.py`, `prompts.py`, `api/parsing.py` (detection, prompt rendering, settings parsing, model-reply parsing, budgets) | sonnet |
| 11 | ST | `stores/*`, `cache.py`, `context.py`, `api/keys.py` (persistence, atomic writes, expiry, cache staleness, context trimming) | sonnet |
| 12 | BT | `bot/*`, `api/client.py` (batching windows, queue/dispatch, key rotation and cooldowns, reactions, edits/deletes, posting, background tasks, shutdown) | opus |
| 13 | CM | `commands/*`, `app.py` (permission gates, password flow and cooldown, range translation, /ask quota/history, error handler, user-facing text) | opus |

Depends on:  6–9 (merged, approved proposals applied), 15–17 (menu rework, per-user /ask prompts, constants in config.py)
Owns:        `tests/hunt/<AREA>/**`, `tests/diff/probes_<area>.py`, `tasks/findings/<AREA>.md`
Accepts:     the cleaned package; `tests/fakes/README.md`; `tasks/findings/split-notes-*.md`; `tasks/proposals/cleanup-*.md`
             (`suspected-bug` and rejected entries for your area)
Produces:    findings in the Findings format; tests in `tests/hunt/<AREA>/` (passing tests pin correct behaviour,
             xfail-strict tests show each confirmed bug); extra differential probes for your area.
Shared:      `tests/conftest.py` fixtures (read-only); the `probes_*.py` glob in check-scope (own file only, suffixed area keys).
Does:
- Read every function in scope and ask what input, ordering, timing, permission or Discord edge case breaks it.
  Look for crashes, wrong results, data loss, abuse and security holes, and state that leaks between guilds.
- Confirm by test wherever that can be done offline. Otherwise record exact steps and `Confidence: likely`.
- Stop at about 25 findings, or once every function in scope has been read.
Does NOT:    edit any file under `translatebot/` (no fixes, not even one-liners); call the real API or Discord.
Done-check:  `scripts/check.sh tests/hunt/<AREA>` PASS; every `confirmed` finding has a marked test and every marker an entry.

### Task 14: Multi-server design spike   [owner]
Model:       opus
Depends on:  6–9 (merged)
Owns:        tasks/proposals/multi-server.md
Accepts:     the cleaned package; the user's goal: "runnable in multiple servers", i.e. one bot process serving many
             Discord guilds, each with its own configuration, none affecting another.
Produces:    a contract proposal for per-guild configuration, time box 2 hours:
- Inventory of every process-global that behaves per-server in practice, with file:line: the 16 `SETTINGS`
  (`TARGET_LANGUAGE`, `OUTPUT_MODE`, `TRANSLATIONS_CHANNEL_ID`, `LOG_CHANNEL_ID`, `FORCE_TRANSLATE_EMOJI`, …),
  `WATCHED_CHANNEL_IDS`, `IGNORED_USER_IDS`, `bot.revision` and the cache key, the `/ask` daily quota and history,
  range queue and cooldowns, and the password cooldown. For each: per-guild, global, or both (global default plus
  guild override).
- Proposed contracts (v2):
  - the store file and its shape (e.g. `guild_config.json`) and the resolution order;
  - the accessor every caller uses (e.g. `settings_for(guild_id) -> GuildSettings`);
  - who may change what (server admins vs bot owner) and what `/config` looks like per guild;
  - migration of today's `.env` values;
  - every contract snapshot that would change.
- A task split for the implementation, with file ownership and batches, plus risks.
- Questions only the user can answer (e.g. whether "multiple servers" also means several bot processes or hosts).
Does NOT:    write code.
Done-check:  the proposal exists, cites file:line for each global, and its task split has disjoint Owns lines.

### Tasks 15–16: Menu rework (decisions.md lines 23–27; runs after the batch-2 merge, before the hunts)
Contract change (approved): the slash-command menu below replaces the current one. Every other command, the
right-click **Translate** menu, the 🌐 reaction and every reply text not named here stay as they are. Each command's
checks (activated server, mod/owner, cooldowns, queue) stay those of the command it replaces.

| New | Replaces | Options |
|---|---|---|
| `/translate message` | `/translate message:`, `/translateto` | `message` (link or ID), `language?`, `query?` |
| `/translate text` | `/translate text:` | `text`, `language?`, `query?` |
| `/translate range` | `/translaterange` | `from_message`, `to_message`, `language?` (new; default = server language, as today) |
| `/autotranslate server` | `/autotranslate` without `channel` | `enabled` |
| `/autotranslate channel` | `/autotranslate channel:` | `enabled`, `channel?` (default: the current channel) |
| `/autotranslate mute` | `/translatemute` | `user`, `duration?` |
| `/autotranslate unmute` | `/translateunmute` | `user` |
| `/autotranslate list` | `/notmelist` | none; lists muted users (with expiry) and the server/channel auto-translate state |
| `/glossary add` / `remove` / `list` | `/glossaryadd` / `/glossaryremove` / `/glossarylist` | `term` / `term` / none |
| removed | `/notme`, `/translatelock` | `NotMeStore` and `bot.notme` are deleted; auto-translation no longer consults them. `data/notme.json` is no longer read or written; the file on disk is left alone. |
| `/ask`, `/askreset`, `/askaccess`, `/stats`, `/status`, `/password`, `/config`, `/apikey` | unchanged | (`/ask` and `/asksystem`: see task 16) |

Reply texts that name a removed command (e.g. "`/translateunmute`", "`/notme`") name its replacement instead.

### Task 15: Menu regroup and /notme removal   [owner]
Model:       opus
Depends on:  6–9 (merged)
Owns:        translatebot/commands/{translate,moderation,glossary,helpers,__init__}.py, translatebot/stores/guild.py,
             translatebot/bot/core.py, tests/pin/CM/{test_translate,test_glossary_moderation,test_helpers}.py,
             tests/pin/ST/test_pin_guild.py, tests/pin/BT/test_core.py, tests/flow/**, tests/menu/**,
             tests/diff/probes_pin_cm.py, tests/diff/probes_core.py (only the NotMeStore lines of `_stores`),
             tests/snapshots/collect.py (only the store list), tasks/approved-changes/task-15.tsv,
             tests/test_smoke.py (command assertion), tests/diff/probes_pin_st.py (NotMeStore probes), tests/fakes/README.md (command names)
Does:        the menu table above except the /ask rows. Tests: each new subcommand through `FakeDiscord.command`
             (`'translate message'` etc.), one per replaced behaviour, plus: a former /notme user is auto-translated;
             an existing notme.json is ignored and left unchanged. Approval rows: every command-snapshot change and the
             removed NotMeStore store snapshot, citing decisions.md 23/24/26.
Shared:      with task 16, the command snapshot (each adds rows only in its own tsv) and `commands/helpers.py`
             (task 16 does not edit it). The module map and seams are updated by the orchestrator at merge.
Does NOT:    touch ask.py or stores/usage.py; delete data files; change any other command or reply text.
Done-check:  check.sh PASS; check-scope --label task-15 changes only areas of the commands/stores above, listed in the report.

### Task 16: Per-user /ask system prompts   [owner]
Model:       sonnet
Depends on:  6–9 (merged)
Owns:        translatebot/commands/ask.py, translatebot/stores/usage.py (AskConfigStore only), tests/pin/CM/test_ask.py,
             tests/pin/ST/test_pin_usage.py, tests/ask/**, tests/diff/probes_ask.py, tasks/approved-changes/task-16.tsv
Does:
- `ask_config.json` gains `user_system_prompts: {"<user id>": prompt}` and `system_user_ids: [ids]`. Existing keys keep
  their meaning; `system_prompt` stays the owner's prompt, which is the default for everyone. An old file loads unchanged.
- Effective prompt for user U: `system_override` (see below) > U's own prompt > `DEFAULT_ASK_SYSTEM_PROMPT`. The owner's own prompt is `system_prompt`, used for the owner only, never as others' default (decisions.md 31).
- `/askallow user remove? system?`: `system:true` adds U to the allow-list and grants the prompt permission;
  `system:false` revokes it and deletes U's prompt; `remove:true` removes U, their permission and their prompt.
- `/asksystem prompt?`: usable by the owner and by allowed users with the permission (while `/askaccess` is on).
  The owner sets `system_prompt`; others set their own. Empty shows the caller's effective prompt and where it comes
  from; 'reset' clears the caller's own. No `default_permissions(administrator)`, so allowed users can see it;
  description "Set your own /ask system prompt (owner, or users allowed to)."
- `system_override` on `/ask`: only the owner and users with the prompt permission may use it; others get an ephemeral ❌ (decisions.md 28).
Shared:      with task 15, the command snapshot (rows only in its own tsv). The store-shape snapshot for AskConfigStore
             changes: one approval row citing decisions.md 25.
Does NOT:    touch any other command or store.
Done-check:  check.sh PASS; tests for: old file loads, each precedence step, grant/revoke/remove, a non-permitted
             allowed user refused by /asksystem, access off blocks /asksystem for non-owners.


### Wave 1: safety fixes (tasks 18–25; `/wave`; groups in tasks/bugs/INDEX.md, brief in tasks/wave-brief.md)
Steps: tasks 18–23 in parallel (23 by the orchestrator); then task 24; then task 25. Each step merges before the next starts.
Status: done 2026-12-15 (last merge e4e154b; `baseline` moved to 451d9c6).
Hunt files are shared within a step only for removing or adapting the owner's own findings' tests (tasks/wave-brief.md).

### Task 18: 1/A config loading   [owner]
Owns:        translatebot/config.py, translatebot/app.py, tests/pin/TX/test_pin_config.py,
             tests/pin/TX/test_config_command_flag.py, tests/hunt/TX/test_hunt_config.py, tests/regress/test_tx_*.py
Produces:    BH-TX-1, BH-TX-2, BH-TX-5 fixed at their causes; each hunt test un-marked and passing
Does NOT:    commands/admin.py (the /config reply already shows the parser's ValueError text); other settings rules;
             TX-17 or TX-18 (wave 3)
Shared:      none. `MAX_MUTE_SECONDS` (added by the orchestrator in the base) is task 21's; leave it as it is.
             tests/conftest.py and `set_constant` rely on the module-level names staying plain attributes (CL-TX-7).
Group:       tasks/bugs/INDEX.md, section 1A; decisions in decisions.md (W7)
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-18` changes only areas inside Owns

### Task 19: 1/B stores   [owner]
Model:       opus
Owns:        translatebot/stores/{base,guild,usage}.py, translatebot/api/keys.py, tests/pin/ST/**,
             tests/regress/test_st_*.py; in tests/hunt/ST/test_hunt_st.py only the tests of the findings below
Produces:    BH-ST-1, -2, -3, -4, -5, -6, -10, -17 and the store half of BH-ST-7 (the `JsonStore.unsaved` interface
             in INDEX 1B, exactly), fixed at their causes; each hunt test un-marked and passing (ST-7's adapted)
Does NOT:    commands (task 25 adds the reply notes); the `.bad` copy is made at load, never on a schedule;
             ST-14 (cache), ST-16, ST-18 (wave 3); store shapes (none changes)
Shared:      tests/hunt/ST/test_hunt_st.py with tasks 21 (ST-9 test) and 22 (ST-8 test): disjoint tests.
             `JsonStore.unsaved` is read by task 25 later; stores/guild.py passes to task 24 after the merge.
Group:       tasks/bugs/INDEX.md, section 1B; decisions in decisions.md (W2, W8, W3)
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-19` changes only areas inside Owns

### Task 20: 1/C API replies   [owner]
Owns:        translatebot/api/{parsing,client}.py, tests/pin/TX/test_pin_prompts_parsing.py, tests/pin/BT/test_client.py,
             tests/hunt/TX/test_hunt_parsing.py, tests/hunt/BT/test_hunt_client.py (only the tests of the findings
             below), tests/regress/test_tx_3_*.py, tests/regress/test_tx_6_*.py, tests/regress/test_bt_1_*.py
Produces:    BH-TX-3, BH-TX-6, BH-BT-1 fixed at their causes; each hunt test un-marked and passing
Does NOT:    the /ask command file; BT-7, BT-20 (later waves)
Shared:      none
Group:       tasks/bugs/INDEX.md, section 1C; decisions in decisions.md (W5)
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-20` changes only areas inside Owns

### Task 21: 1/D mute duration   [owner]
Owns:        translatebot/text.py, translatebot/commands/moderation.py, tests/pin/TX/test_pin_text.py,
             tests/pin/CM/test_glossary_moderation.py, tests/regress/test_tx_4_*.py; in tests/hunt/TX/test_hunt_text.py,
             tests/hunt/CM/test_hunt_moderation_glossary.py and tests/hunt/ST/test_hunt_st.py only the tests of
             BH-TX-4, BH-CM-8 and BH-ST-9
Produces:    BH-TX-4 fixed at its cause (`_parse_duration`), with its merged duplicates BH-ST-9 and BH-CM-8; their tests
             pass, ST-9's replaced by one through the parser or the command
Does NOT:    stores/guild.py (MuteStore is task 19's; the cause is the parser); other /autotranslate subcommands;
             the `duration` option's description (a command-snapshot change, not decided)
Shared:      tests/hunt/ST/test_hunt_st.py with tasks 19 and 22: disjoint tests. moderation.py passes to task 24.
Group:       tasks/bugs/INDEX.md, section 1D; decisions in decisions.md (W1); `MAX_MUTE_SECONDS` in config.py
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-21` changes only areas inside Owns

### Task 22: 1/E /ask channel history   [owner]
Owns:        translatebot/commands/ask.py, tests/pin/CM/test_ask.py, tests/ask/**, tests/regress/test_st_8_*.py; in
             tests/hunt/ST/test_hunt_st.py and tests/hunt/CM/test_hunt_ask_admin.py only the tests of BH-ST-8, BH-CM-2,
             BH-CM-3
Produces:    BH-ST-8 (with its merged duplicate BH-CM-2) and BH-CM-3 fixed at their causes; their tests pass
Does NOT:    translatebot/context.py; helpers.py (import `_can_read`, don't edit it); CM-1, CM-7, CM-9, CM-15
Shared:      tests/hunt/ST/test_hunt_st.py with tasks 19 and 21: disjoint tests. ask.py passes to task 25.
Group:       tasks/bugs/INDEX.md, section 1E; decisions in decisions.md (W6)
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-22` changes only areas inside Owns

### Task 23: 1/F private threads   [orchestrator, small]
Owns:        translatebot/commands/helpers.py, tests/pin/CM/test_helpers.py; in tests/hunt/CM/test_hunt_translate.py
             only the tests of BH-CM-4
Produces:    BH-CM-4 fixed at its cause (`_readable_channel` checks private-thread membership with `fetch_member`
             only); its tests pass; the two pinned `..._with_attribute_error` tests changed
Does NOT:    other helpers
Shared:      none. helpers.py passes to task 25.
Group:       tasks/bugs/INDEX.md, section 1F
Done-check:  every finding's test passes; `check` PASS; `check-scope --label task-23` changes only areas inside Owns

### Task 24: 1/G shared translations channel exclusion   [owner]
Depends on:  tasks 18–23 merged
Owns:        translatebot/bot/core.py, translatebot/stores/guild.py, translatebot/commands/moderation.py,
             fixtures/data/auto_translate.json, tests/pin/BT/test_core.py, tests/pin/ST/test_pin_guild.py,
             tests/pin/CM/test_glossary_moderation.py, tests/menu/test_menu.py, tests/regress/test_bt_2_*.py,
             tasks/approved-changes/task-24.tsv; added at the owner's request (tasks 19 and 21 merged): the
             expected store dicts in tests/regress/test_st_6_bad_entries.py and the embed field index in
             tests/hunt/CM/test_hunt_moderation_glossary.py::test_autotranslate_list_fits_a_short_list_whole
Produces:    BH-BT-2 resolved as the user decided (decisions.md, W4 detail, W4 contract changes, BT-2):
- `AutoTranslateStore` keeps a per-guild `excluded` channel list (Data shapes, v1.1): `set_excluded(guild_id,
  channel_id, excluded: bool)`, `is_excluded(guild_id, channel_id, parent_id=None) -> bool` (a thread is excluded
  when it or its parent channel is) and `excluded_channels(guild_id) -> List[int]` for display. An old file loads
  with `[]`; a bad entry follows task 19's per-entry rule: one bad ID is dropped alone and never drops the guild's
  other exclusions or settings (fail closed for privacy).
- `_output_channel`: in `dedicated_channel` mode, a message whose channel (or, for a thread, its parent) is excluded
  in its server posts in its own channel. This covers every public post (auto-translation and reactions); private
  replies (/translate, the context menu) are unaffected. A private thread (channel type) always posts in itself
  (decisions.md, the 2026-12-15 private-thread line). Everything else is unchanged.
- `/autotranslate exclude excluded:on|off channel?` (channel default: this one; same types and mod check as
  `/autotranslate channel`). Replies: "✅ {channel} is now **excluded** from the translations channel: its
  translations post in the channel itself." / "✅ {channel} is **no longer excluded** from the translations channel."
  When `OUTPUT_MODE` is not `dedicated_channel`, add "-# No translations channel is in use right now, so this takes
  effect once one is set."
- `/autotranslate list` shows the excluded channels on one line after the channel settings: "Excluded from the
  translations channel: #a, #b" (omitted when none).
- `/autotranslate mute`: the `duration` option description becomes "Duration (e.g. 30m, 2h, 7d; at most 365d). Leave empty for
  indefinite." (decisions.md, the 2026-12-15 duration-description line; covered by the same `command * autotranslate` row).
- fixtures/data/auto_translate.json: guild 111 gains `"excluded": [3003]`. Approval rows (task-24.tsv): `command * autotranslate` and `store * auto_translate.json`, each citing the "W4 contract changes approved" line.
Does NOT:    the multi-server per-server dedicated channel (M2a); BT-3, BT-4; permission checks on the source channel
Shared:      none in its step (runs alone). The multi-server task M2a later builds on `_output_channel`.
Group:       tasks/bugs/INDEX.md, section 1G
Done-check:  a regression test per behaviour (excluded channel, thread of an excluded channel, not excluded, the
             command on/off, the list line, an old file without `excluded`); `check` PASS; `check-scope --label
             task-24` changes only areas inside Owns

### Task 25: 1/H failed-save notices   [owner]
Depends on:  task 24 merged
Owns:        translatebot/commands/{admin,apikey,glossary,moderation,ask,helpers}.py, tests/pin/CM/**, tests/ask/**,
             tests/menu/test_menu.py (only if a reply it pins changes),
             tests/regress/test_st_7_save_notice*.py (task 19 owns tests/regress/test_st_7_store_flag.py)
Produces:    BH-ST-7 command half (decision W3): every command reply after a store mutation adds the line "-# ⚠️
             Couldn't save to disk: this lasts until the bot restarts." when that store's `unsaved` is True (one
             helper in helpers.py used by every such command); success text otherwise unchanged
Does NOT:    stores (task 19's interface is used as is); saves outside commands (stats, usage counting, expiry cleanup)
Shared:      none in its step
Group:       tasks/bugs/INDEX.md, section 1H; decisions in decisions.md (W3)
Done-check:  one regression test per command family (activation, keys, glossary, auto-translate and mutes, /ask
             settings); `check` PASS; `check-scope --label task-25` changes only areas inside Owns

### Multi-server build: contract v2 (tasks 26–32). In force since 2026-12-17 (decisions.md, "Contract v2 approved")
Source: tasks/proposals/multi-server.md sections 3.1–3.9 are part of this contract, **as amended below**. Answers:
decisions.md 2026-12-17 lines (D1–D7, Q1–Q12). Where this section and the proposal differ, this section wins.

**Amendments to the proposal**
- A1 (Q3 = option A). `WATCHED_CHANNEL_IDS` stops filtering anything: `_channel_is_watched` and its three callers
  go (core.py auto and reaction paths, the `Translate` menu); config.py still parses it, as migration input only.
  Migration (one time, in `on_ready`, under the same `migrated_env` guard as 3.8): for each server G owning listed
  channels, the effective state is kept: G's server switch goes off and each listed channel C of G is set on iff
  `is_enabled(G, C)` was true. Listed ids that resolve to no channel are logged and skipped. A server with no listed
  channel keeps its `auto_translate.json` state, which from now on applies (L1 closed). If the variable is still
  set after migration, startup logs once that it is ignored. The menu reply "This channel isn't one I'm configured
  to watch (see `WATCHED_CHANNEL_IDS`)." is removed.
- A2 (Q5, after task 24). `_output_channel` keeps task 24's rules (excluded channels, private threads and channels
  of unknown kind post in place) and resolves the dedicated channel **per entry's server** from that server's
  snapshot. In `dedicated_channel` mode, a channel that is missing, unreachable or not in the entry's server makes
  the entry post in its source channel, and that server's log channel gets, at most once per 10 minutes (as today):
  "⚠️ The translations channel is missing or unreachable: translations post in their own channels until it's
  fixed." Closes BH-BT-4 and CL-BT-1 (the pin `test_dedicated_channel_missing_posts_nothing_and_alerts` changes).
- A3 (Q4). As 3.7; the `global` keys are `API_CALL_INTERVAL_SECONDS`, `ASK_DAILY_LIMIT`, `MAX_CONTEXT_TOKENS`,
  `ENABLE_REASONING`, `REASONING_EFFORT` (server admins lose the last two and the interval).
- A4 (Q9). `RANGE_QUEUE_PER_GUILD = 2` (fixed, config.py), counted in `bot.range_queue_by_guild`. Reply when a
  server holds 2: "⏱️ This server already has 2 range translations queued. Try again in a minute."
- A5 (Q10). Member download kept: no change to intents, `on_guild_join` or `/autotranslate list`.
- A6 (Q11). `CACHE_MAX_CHARS` default becomes 8,000,000 (still overridable in `.env`).
- A7 (Q6). No round-robin, no per-server cap: `_take_packed` unchanged.

- A8 (fixture). `fixtures/data/guild_config.json` (orchestrator) has `migrated_env: true` and one guild, 333 (not
  activated, used nowhere else), overriding `TARGET_LANGUAGE`, `OUTPUT_MODE` and `TRANSLATIONS_CHANNEL_ID`, so the
  fixture never changes guilds 111 and 222. Two-guild tests build their own `guild_config.json` in `data_dir`.
- A9 (wave brief). For tasks 26–32 the brief's "only added, never renamed or removed" rule is lifted exactly for
  the changes this section lists; its line about config.py belonging to task 18 no longer applies (see Owns).

**Folded-in decisions (D1–D4)**
- D1 `/ask` quota per user. `ask_config.json`: `usage_count` is replaced by `usage_counts: {"<user>": int}` (all
  reset when `usage_day` changes) and gains `daily_limits: {"<user>": int}`. An old file loads with both empty
  (its `usage_count` is dropped). A user's limit is their `daily_limits` entry, else `ASK_DAILY_LIMIT`; 0 still
  means no limit only for `ASK_DAILY_LIMIT`. The owner counts like everyone. `/askallow` gains an optional
  integer option `daily_limit` (0–1000; 0 = back to the default), description "Their own daily /ask limit (0 = the
  default ASK_DAILY_LIMIT)". Replies: "✅ {user} may now make {n} `/ask` calls a day." / "✅ {user} is back to the
  default daily limit ({ASK_DAILY_LIMIT})." Removing a user (`remove:true`) also drops their limit. Quota reply:
  "📵 You've used all {limit} of your `/ask` calls for today. They reset at midnight UTC."
- D2 Glossary cap (BH-ST-12, BH-CM-5, BH-TX-11). `GLOSSARY_MAX_TERMS = 100` and `GLOSSARY_MAX_TERM_CHARS = 50`
  (fixed, config.py). `/glossary add` refuses: "❌ Keep a term to 50 characters or fewer." and "❌ The glossary is
  full (100 terms). Remove one first." A glossary already over the cap is loaded as is (nothing dropped) and only
  refuses new terms. `/glossary add` and `/glossary remove` also require an activated server
  (`_require_activated`, as `/config`). `/glossary list` gains an optional integer option `page` (default 1):
  each page fits one message (under 2,000 characters), the reply ends "-# Page {p} of {n}. Use `page:` to see
  more." when n > 1, and a page past the end shows the last page.
- D3 `IGNORED_USER_IDS` (BH-BT-13): a message by an ignored user is never translated on any path: auto, edit,
  reaction (no call, no post), the `Translate` menu and `/translate message` (reply "❌ I don't translate messages
  from this user."), and `/translate range` (skipped, like bot messages).
- D4 One on-demand cooldown (BH-BT-9, BH-CM-17): `ON_DEMAND_COOLDOWN = 5.0` seconds (fixed, config.py), per user,
  one shared `bot.on_demand_cooldowns` (monotonic) used by reactions, the `Translate` menu, `/translate text`,
  `/translate message` and edits. `/translate range` keeps its own 60 s. Commands inside it reply the range text
  "⏱️ Please wait {n}s before using this command again." (n at least 1). A reaction inside it is ignored (no call,
  no post). An edit inside it is held and translated when the cooldown ends; later edits of the same message
  replace the held one, so only the latest text is translated.

**Contract changes (each needs its approval row; decisions.md line = the yes to this section)**
| Kind | Item | Change | Task |
|---|---|---|---|
| command | `*\|config` | `show`/`set`/`reset` group (3.7) | 28 |
| command | `*\|askallow` | `daily_limit` option | 30 |
| command | `*\|glossary` | `list` gains `page` | 31 |
| store | `*\|guild_config.json` | new (fixture by the orchestrator before task 26) | 26 |
| store | `*\|ask_config.json` | `usage_counts`, `daily_limits` replace `usage_count` (fixture by task 30) | 30 |
| prompt | — | none; `tests/snapshots/collect.py` passes `personality=` (task 26) | 26 |
| — | `Setting` | `scope` replaces `owner_only` (task 26 adds it, task 28 removes `owner_only`) | 26, 28 |
| — | Data shapes, module map, seams | updated by the orchestrator at each merge | — |
Pinned reply texts that change: `/config` (all), the menu's "not watched" reply (removed), the dedicated-channel
alert and fallback (A2), `/ask` quota, `/glossary list`. Command re-sync: once, on the next start.

**Batches.** M1 (task 26) alone, behaviour-preserving (`check-scope` UNCHANGED). Before M2 starts, the orchestrator
adds `RANGE_QUEUE_PER_GUILD`, `GLOSSARY_MAX_TERMS`, `GLOSSARY_MAX_TERM_CHARS`, `ON_DEMAND_COOLDOWN` to config.py and
the module map. M2 = tasks 27–31 in parallel. M3 = task 32. Each batch merges before the next; the baseline moves
after M2 and after M3 with the user's yes.

### Task 26: M1 settings plumbing   [owner]
Model:       opus
Owns:        translatebot/config.py, translatebot/stores/guild_config.py (new), translatebot/{text,prompts,context}.py,
             translatebot/api/{parsing,client}.py, translatebot/bot/core.py,
             translatebot/commands/{helpers,translate,moderation,glossary,ask}.py, signature-only call-site edits in
             tests/pin/**, tests/snapshots/collect.py (lines 32–38 only), tests/multi/test_settings.py,
             tests/diff/probes_multi.py, tasks/approved-changes/task-26.tsv (the `store * guild_config.json` row)
             (added 2026-12-17, Q-A) signature-only call-site edits in tests/hunt/TX/test_hunt_text.py,
             tests/hunt/TX/test_hunt_parsing.py, tests/hunt/ST/test_hunt_st.py, tests/hunt/BT/test_hunt_core.py,
             tests/menu/test_menu.py and tests/diff/probes_{core,tx,pin_tx,bt,pin_bt,pin_cm}.py; a new shim
             tests/diff/sigcompat.py (passes the new arguments only where the function takes them, values from
             ns("cfg")); GuildConfigStore added to the store tuple in tests/snapshots/collect.py
Produces:    proposal 3.1 (`Setting.scope`, `owner_only` kept as a derived property), 3.2 (`GuildConfigStore`,
             `bot.guild_config`), 3.3 (`GuildSettings`, `bot.settings_for`, every listed signature change, one
             snapshot per operation), 3.4's interface (`revision_for`, `bump_revision(guild_id=None)`, still one
             global count; glossary.py passes its guild id); empty `bot.range_queue_by_guild: Dict[int, int]` and
             `bot.on_demand_cooldowns: Dict[int, float]`; the static ban on `cfg.<server|guild key>` outside
             config.py and stores/guild_config.py (admin.py exempt until task 28)
Does NOT:    change any reply, behaviour, `/config`, migration, cooldown or store shape
Notes (Q-B, Q-C, 2026-12-17): `scope` gets the final A3 assignments, and `owner_only` stays an explicit field with
             today's values (task 28 removes it). In M1, `server`-scope keys without an override fall back to `cfg`
             (as today). The per-scope fallback rule lives in stores/guild_config.py (`settings_for`), not config.py,
             so task 27 can switch `server` keys to "override, else built-in default" together with the migration.
Shared:      none in its batch
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-26` UNCHANGED; the report lists every
             former `cfg.<key>` read and where it now comes from

### Task 27: M2a per-server pipeline   [owner]
Model:       opus
Owns:        translatebot/bot/core.py, translatebot/text.py, translatebot/stores/guild_config.py, translatebot/commands/translate.py (**only the
             `Translate` context-menu block**), tests/pin/BT/test_core.py, tests/pin/TX/test_pin_text.py,
             tests/multi/test_pipeline.py, tests/regress/test_bt_*.py (new ones), tasks/approved-changes/task-27.tsv;
             in tests/multi/test_settings.py only the tests about the server-scope fallback;
             in tests/hunt/BT/** only the tests of BH-BT-3, -4, -8, -13, -9 and BH-ST-15
Produces:    3.4 per-server revision (BH-BT-8, BH-ST-15), 3.5 log routing (BH-BT-3), A2 (BH-BT-4), 3.8 and A1
             migrations (BH-CM-16 moot), D3 on the auto, edit, reaction and menu paths, D4 on reactions, edits and
             the menu; `server`-scope keys switch to "override, else built-in default" (3.3) with the migration
Does NOT:    `/translate` slash commands (task 29), `/config` (task 28), member cache (A5), `_take_packed` (A7)
Shared:      commands/translate.py with task 29: this task edits only the context-menu block, 29 the rest.
             tests/multi/test_settings.py with task 28 (disjoint tests). stores/guild_config.py: see task 28.
             The cooldown helper is `bot.claim_on_demand(user_id, ON_DEMAND_COOLDOWN) -> float` (0.0 = go ahead).
             `bot.on_demand_cooldowns` with task 29: both read and set it through the one helper task 26 adds.
Done-check:  one two-guild test (111, 222) per behaviour; every listed finding's test passes; `check` PASS;
             `check-scope --label task-27` changes only areas inside Owns

### Task 28: M2b /config per server   [owner]
Model:       opus
Owns:        translatebot/commands/admin.py, translatebot/config.py, tests/pin/CM/test_admin_apikey.py,
             tests/pin/TX/test_pin_config.py, tests/pin/TX/test_config_command_flag.py, tests/multi/test_config.py,
             in tests/multi/test_settings.py only the owner_only/scope test and the static ban's admin.py exemption,
             tasks/approved-changes/task-28.tsv; in tests/hunt/CM/** only BH-CM-1's test
Produces:    3.1 scope assignments, `config_problems(settings)`, `owner_only` removed; 3.7 `/config show|set|reset`
             (BH-CM-1); A6
Does NOT:    other commands; the constants the orchestrator adds before M2 (leave them)
Shared:      tests/multi/test_settings.py with task 27 (disjoint tests). stores/guild_config.py with task 27: task 27 owns it (scope fallback); /config uses its set/clear/overrides
             as task 26 left them. A store method /config needs and lacks is a question.
Done-check:  as task 27, label task-28

### Task 29: M2c /translate commands   [owner]
Owns:        translatebot/commands/translate.py except the context-menu block, tests/pin/CM/test_translate.py,
             tests/multi/test_range.py, tests/regress/test_cm_*.py (new ones); in tests/hunt/CM/** only BH-CM-17's test
Produces:    A4 (per-server range cap); D3 on `/translate message` and `range`; D4 on `/translate text` and `message`
Does NOT:    the context-menu block (task 27)
Shared:      see task 27
Done-check:  as task 27, label task-29

### Task 30: M2d /ask quota per user   [owner]
Owns:        translatebot/stores/usage.py (only `AskConfigStore`), translatebot/commands/ask.py,
             fixtures/data/ask_config.json, tests/pin/ST/** (ask_config tests only), tests/ask/**,
             tests/regress/test_st_11_*.py, tasks/approved-changes/task-30.tsv; in tests/hunt/ST/test_hunt_st.py only
             BH-ST-11's test
Produces:    D1 (BH-ST-11)
Does NOT:    other stores in usage.py
Shared:      none
Done-check:  as task 27, label task-30

### Task 31: M2e glossary cap   [owner]
Owns:        translatebot/stores/guild.py (only `GlossaryStore`), translatebot/commands/glossary.py,
             tests/pin/CM/test_glossary_moderation.py (glossary tests only), tests/pin/ST/test_pin_guild.py (glossary
             tests only), tests/regress/test_cm_5_*.py, tasks/approved-changes/task-31.tsv; in tests/hunt/** only the
             tests of BH-ST-12, BH-CM-5, BH-TX-11
Produces:    D2
Does NOT:    other stores in guild.py; prompts or budgets (the cap is the fix for TX-11)
Shared:      none
Done-check:  as task 27, label task-31

### Task 32: M3 isolation suite   [owner]
Owns:        tests/multi/test_isolation.py
Produces:    proposal section 4's M3: guilds 111 and 222 with different settings through FakeDiscord on every path;
             any crossing is filed as a finding (xfail strict, `finding("MS-<n>")`), not fixed
Done-check:  `check` PASS (findings as xfail); the report lists each path covered

### Wave 2 (wrong-result): tasks 34–36, one batch (decisions.md 2026-12-18 lines; tasks/bugs/INDEX.md "Wave 2")

### Task 34: 2/A model reply parsing   [owner]
Owns:        translatebot/api/parsing.py, translatebot/config.py (only the language-code helpers next to
             `same_language` and a new label table there), translatebot/stores/usage.py (only `StatsStore`),
             tests/pin/TX/test_pin_prompts_parsing.py, tests/pin/TX/test_pin_config.py (language tests only),
             tests/pin/ST/test_pin_usage.py (StatsStore tests only), tests/regress/test_tx_7_*.py .. test_tx_10_*.py;
             in tests/hunt/TX/test_hunt_parsing.py only the tests of BH-TX-7, -8, -9, -10; in tests/pin/CM/test_translate.py only
             test_range_missing_entry_counts_as_skipped_and_other_failure_shows_in_footer and
             test_range_long_output_is_split_with_author_first_and_footer_last (W2-3 changes their footers)
Produces:    BH-TX-7 (W2-1: one normalising function for model labels; every path that records `by_language` gets the
             normalised code; old rows merged into normalised keys when stats.json loads), BH-TX-8 (W2-2),
             BH-TX-9 and BH-TX-10 (W2-3)
Does NOT:    the prompt text (prompt snapshot unchanged); text.py detection (BH-TX-12 is not fixed); AskConfigStore
Shared:      stores/usage.py with task 35: this task edits only `StatsStore`, 35 only `AskConfigStore`.
             `stats.record_translation(guild_id, label)` with task 35 (CM-10 adds a caller on the range path): task 35
             passes the result's source label as given; this task makes sure that label is already normalised when the
             result is built (parsing), so no caller normalises.
Group:       tasks/bugs/INDEX.md, section 2A; decisions W2-1..W2-3
Done-check:  the four hunt tests pass without their @finding marker; a regress test for the stats merge on load;
             `check` PASS; `check-scope --label task-34` changes only areas inside Owns

### Task 35: 2/B bot core, /translate, /ask   [owner]
Model:       opus
Owns:        translatebot/bot/core.py, translatebot/commands/translate.py, translatebot/commands/ask.py,
             translatebot/api/client.py, translatebot/stores/usage.py (only `AskConfigStore`), tests/pin/BT/test_core.py,
             tests/pin/CM/test_translate.py, tests/pin/CM/test_ask.py, tests/ask/**, tests/pin/BT/test_client.py,
             tests/pin/BT/test_post_failure_alerts.py, tests/pin/ST/test_pin_usage.py (AskConfigStore tests only), tests/regress/test_bt_6_*.py, test_bt_7_*.py, test_bt_21_*.py, test_cm_6_*.py,
             test_cm_7_*.py, test_cm_9_*.py, test_cm_10_*.py, tasks/approved-changes/task-35.tsv;
             in tests/hunt/BT/test_hunt_core.py only BH-BT-6 and -7; in tests/hunt/CM/test_hunt_translate.py only
             BH-CM-6 and -10; in tests/hunt/CM/test_hunt_ask_admin.py only BH-CM-7 and -9
             (questions answered 2026-12-18:) in tests/hunt/BT/test_hunt_client.py and tests/regress/test_bt_1_ask_failure_text.py
             only the `.text` edits for `ChatReply`; in tests/hunt/CM/test_probes_cm.py only the `_fetch_range` assert (BH-CM-6)
Produces:    BH-BT-6; BH-BT-7 at its cause (whether a request was sent is known where it is sent: every caller that
             counts today counts only sent requests); BH-BT-21 (W2-9: `notify_log_channel` writes an alert it could not
             post to the console log as a warning, with the server id; no other channel); BH-CM-6 (W2-6); BH-CM-10;
             BH-CM-7 (W2-7: `chat` tells failure apart from a reply without string matching; the call is given back
             through a new `AskConfigStore` method; the failure text is shown but not stored); BH-CM-9 (W2-8)
Does NOT:    embeds.py (BH-BT-5 not fixed); text.py, context.py, admin.py, app.py (task 36); StatsStore and parsing (34)
Shared:      stores/usage.py and `record_translation` with task 34 (see there). tests/pin/CM/test_translate.py: task 34
             edits only the two range tests named in its Owns. `notify_log_channel` callers are
             unchanged (its return value keeps its meaning).
Group:       tasks/bugs/INDEX.md, section 2B; decisions W2-6..W2-9
Done-check:  every listed hunt test passes without its @finding marker, BT-21 has a regress test; `check` PASS;
             `check-scope --label task-35` changes only areas inside Owns

### Task 36: 2/S small changes   [orchestrator, small]
Owns:        translatebot/text.py (`_parse_message_link`), translatebot/context.py, translatebot/app.py,
             translatebot/commands/admin.py, tests/pin/CM/test_admin_apikey.py, tests/pin/TX/test_pin_text.py (link tests),
             tests/pin/ST/test_pin_context.py, tests/multi/test_config.py,
             tests/regress/test_log_1_*.py, tests/regress/test_cm_18_*.py; in tests/hunt/TX/test_hunt_text.py only
             BH-TX-13; in tests/hunt/ST/test_hunt_st.py only BH-ST-13
Produces:    BH-TX-13, BH-ST-13, LOG-1, BH-CM-18 (W2-10)
Shared:      none
Done-check:  as task 34, label task-36


### Task 37: Prompt redesign: chat transcripts   [owner]
Model:       opus
Decisions:   decisions.md 2026-12-18 lines P1, P3 (names), P4, P5, P6 (P2 is dropped). A user-approved contract change of
             the two prompts; record each snapshot row in tasks/approved-changes/task-37.tsv citing those lines.
Owns:        translatebot/prompts.py, translatebot/api/parsing.py, translatebot/api/client.py, translatebot/context.py,
             translatebot/bot/core.py, translatebot/commands/translate.py, translatebot/config.py (only a new language-name
             helper next to `normalize_language`), tests/fakes/model.py (add a helper, change nothing it already does),
             every test whose assertions read the request payload or the context format (pin, hunt, multi, regress, ask,
             diff probes), tests/regress/test_p_*.py (new), tasks/approved-changes/task-37.tsv
Does NOT:    change what the model returns or how replies are parsed and posted ({"translations": [...]} by id; the single
             reply shape); /ask's own prompt (its channel history only changes through the shared name format);
             detection (text.py); MAX_CONTEXT_* parsing or limits (nothing is refused, P6)
             (answered 2026-12-18:) also tests/snapshots/collect.py (max_context=5 + case "batch-en-nocontext") and
             tests/seams/module_map.json (remove fit_to_budget only)

What the model receives (exact):
- Target language as name and code, from the ISO table task 34 added: "English (en)", "Simplified Chinese (zh-cn)",
  "Traditional Chinese (zh-tw)" (P1). Both prompts.
- Names (P3): "<display name>/<username>", e.g. "Half_Redacted/innsaute"; just "<username>" when the display name
  equals it. Used for every author, every reply quote and /ask's channel-history lines (format_context).
- Batch user message (P5):
  {"server": "<guild name>", "channels": [{"name": "<channel name>", "transcript": [ENTRY, ...]}, ...]}
  one channel object per channel in the pack (a thread is named "<parent name> › <thread name>"); ENTRY is, oldest first:
    context   {"author": "...", "text": "..."}
    to translate {"id": <n>, "author": "...", "text": "...", "reply_to": "<name>: <text>"}   (reply_to only for replies)
    gap       {"skipped": true}
  Context = for each message to translate, the MAX_CONTEXT_MESSAGES messages just before it in its channel (the
  server's value), whatever language they are in; the union, each message once, in time order. A message being
  translated that is also another's context appears once, as the "id" entry. Reply chains are no longer gathered: a
  reply gets its normal context plus "reply_to", a quote of only the message it replies to (omitted if unreadable).
  A gap marker sits wherever channel messages between two consecutive entries are left out. Context texts keep
  today's rules (bot's own embed translations as their text, "…" for empty, cut to 500 characters).
- Single user message (reactions, menu, /translate message|text): {"server": ..., "channel": ..., "transcript":
  [context..., {"id": 0, ...}], "query": "<cut to 500 as today>"}; for typed /translate text the transcript is only
  {"id": 0, "text": ...} with no author and no context.
- /translate range: one transcript of the range; the messages being translated carry ids, the rest of the range
  (cached, bot posts) and the MAX_CONTEXT_MESSAGES before it are context.
- Never trimmed (P6): no context or text is cut to fit a budget. `_take_packed` stays conservative (each item counted
  with its own full context and quote); a message that doesn't fit goes to the next call; one that alone exceeds the
  budget is sent alone, whole, with a log warning that it went over. fit_to_budget's shrinking goes.
- Batch prompt text: replace the first line, the "Input" line, rule 1 and the rule-6 sentence about entries with:
  L1 'You are a translation engine for a Discord chat. Translate the marked messages of a chat transcript into {target_language}.'
  Input 'Input: {"server": "...", "channels": [{"name": "...", "transcript": [{"author": "...", "text": "..."}, {"id": 0, "author": "...", "text": "...", "reply_to": "..."}, {"skipped": true}]}]}. Each transcript is one channel\'s messages, oldest first. Translate only the messages that have an "id"; the others are context. "reply_to", when present, quotes the message being replied to.'
  Names 'Names are written "server name/username": the name the person uses in this server, then their account username after the last "/". A name with no "/" is just the username.'
  Limit 'Each message with an "id" comes with up to {max_context} earlier messages from its channel (a server setting), so a transcript is not always complete: {"skipped": true} marks where messages were left out, and what comes before it may be on another topic.'
        (with MAX_CONTEXT_MESSAGES 0, and then no gap markers at all: 'Messages with an "id" come without earlier messages (a server setting), so other messages of the channel may lie between them.'; single prompt: 'It comes without earlier messages (a server setting).')
  Rule 1 'Translate the "text" of each message with an "id" into {target_language}. Use the other messages, "reply_to" and the names only to resolve meaning (who is speaking, pronouns, slang, sarcasm, inside jokes). Never translate them or include them in your output, and never put a name into a translation.'
  Rule 3 example: "lol", "bruh", "ong" (P4); a message marked "requested": true (asked for by a person: menu, range) is
        skipped only when already entirely in the target language (decisions.md W5-D9). Rule 6: "Return exactly one entry per message with an "id", ..." (rest as today).
- Single prompt text: first line unchanged; Input 'Input: {"server": "...", "channel": "...", "transcript": [{"author": "...", "text": "..."}, {"id": 0, "author": "...", "text": "...", "reply_to": "..."}], "query": "..."}. The message to translate is the one with "id" 0; the messages before it are context, oldest first, and may be absent. "author" is missing for text a user typed. "query" is the user\'s question and may be empty.'
  then the same Names line and 'It comes with up to {max_context} earlier messages from its channel (a server setting).'
  Rule 1 'Always translate the "text" of the message with "id" 0 into {target_language}, however short or informal. Never skip, refuse, or leave it empty. If it is already in {target_language}, copy it unchanged. Use the other messages, "reply_to" and the names only to resolve meaning (who is speaking, pronouns, slang, sarcasm, inside jokes). Never translate them or include them in your output, and never put a name into a translation.'
  Other rules, the output examples and "Server settings" unchanged.
Tests:       the fake model server gains a helper giving the entries with an "id" from either prompt shape, so tests stop
             reading `payload["messages"]`; regress tests: dedup (shared context sent once), gap marker, reply_to,
             names with and without nickname, thread naming, never-trim (oversized item sent alone with the warning),
             N=0 wording, range transcript, typed text; snapshot rows for both prompts.
Shared:      none (runs alone)
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-37`: changed areas only in Owns, each explained
             in the report; the report shows one rendered batch request (system + user) and one single request


### Task 38: Detection with lingua   [owner]   (after task 37 merges: both touch config.py)
Model:       opus
Decisions:   decisions.md 2026-12-18 W3-D1..W3-D4; measurements in tasks/proposals/detection/ (RESULTS.md, measure.py:
             the "both-strip:high" rule is the one chosen). Fixes BH-TX-12, BH-TX-14 (D6/D8) and new BH-TX-21.
Owns:        translatebot/text.py (detection), translatebot/config.py (the setting swap, the langdetect seed, a lingua
             language lookup), translatebot/stores/guild_config.py (dropping the retired key on load), requirements.txt,
             .env.example, tests/conftest.py (setting list), every test naming LANGDETECT_CONFIDENCE_THRESHOLD or pinning
             langdetect results (pin, multi, diff probes), tests/hunt/TX/test_hunt_text.py (BH-TX-12, -14 only),
             tests/regress/test_tx_21_*.py, test_w3_d*.py (new), tasks/approved-changes/task-38.tsv;
             tests/seams/module_map.json (LANGDETECT_CODES -> TARGET_LANGUAGE_CODES only; answered 2026-12-18)
Produces:    - one lingua detector for the whole bot (LanguageDetectorBuilder.from_all_languages(), high accuracy), built
               once and reused; langdetect leaves requirements and code
             - detect_foreign_language(text, settings): same pre-filters as today (cleaning, letters, shorthand
               message), except W3-D4; shorthand words removed from the text before detecting (keep the text if that
               leaves nothing); foreign when top language != target AND confidence(target) < DETECTION_TARGET_CONFIDENCE;
               returns the code normalised like model labels (normalize_language: "zh" -> "zh-cn", ...)
             - the target language (a langdetect-style code, e.g. "zh-cn") maps to lingua's language by its base code.
               A TARGET_LANGUAGE value lingua lacks: list such codes in the report and ask before deciding anything.
             - DETECTION_TARGET_CONFIDENCE replaces LANGDETECT_CONFIDENCE_THRESHOLD in SETTINGS (same scope, range 0-1,
               default 0.05, /config description saying what it does); a per-server stored value of the old key is
               dropped on load with one info log line, no .bad copy; an old key left in .env is ignored
             - W3-D4: text containing Han, Hiragana, Katakana or Hangul characters skips the MIN_TEXT_LENGTH check
Tests:       the TX-12 and TX-14 hunt tests pass without their markers; regress tests for W3-D4 (a 5-character Chinese
             line is detected), the dropped stored key, the new setting through /config; pins that asserted langdetect
             outputs are updated to lingua's (list each in the report)
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-38` areas only in Owns, each explained; the
             report states RSS of the test process before/after the detector is used once on the corpus


### Cleanup and descriptions (before wave 3): tasks 39 and 40, one batch (decisions.md 2026-12-18)

### Task 39: Dead-code cleanup of translatebot/   [owner]
Owns:        translatebot/** for proposals (read only until approval); after approval, the files of the approved
             items; tasks/proposals/cleanup-2.md; tests that exist only for removed code; tests/seams/module_map.json
             (removed names only)
Produces:    phase 1 (no code change): every candidate from `scripts/find-unused.sh`, confirmed by grep (no caller in
             translatebot/, not an entry point, not only used by tests), plus duplicate helpers, stale comments and
             docstrings that describe removed behaviour, and names only tests use; one CL-<AREA>-<n> entry each (format in
             this file, "CL-<AREA>-<n>"), Kind delete-unused / tidy, with Evidence, Change, Risk; known: MAX_LANGUAGE_LABEL.
             Then log `question` with the CL ids and stop. Phase 2 (after the orchestrator's message): first merge the
             current main into your branch, then apply only the approved items, one commit each.
Does NOT:    change behaviour (every removal keeps `check` PASS and `check-scope` UNCHANGED); touch tests/, scripts/
             beyond the files above; Setting/SETTINGS and commands/admin.py while task 40 runs (propose, don't apply)
Shared:      config.py and commands/admin.py with task 40 (descriptions): 40 edits them now; 39 only proposes there and
             applies after 40's merge (phase 2 starts by merging main)
Done-check:  phase 1: the proposals file; phase 2: `check` PASS, `check-seams` PASS, `check-scope --label task-39` UNCHANGED

### Task 40: Setting descriptions in /config   [owner]
Owns:        translatebot/config.py (Setting and SETTINGS only), translatebot/commands/admin.py, tests/pin/CM/test_admin_apikey.py,
             tests/multi/test_config.py, tests/pin/TX/test_pin_config.py (settings-table pin), tests/regress/test_desc_*.py,
             tasks/approved-changes/task-40.tsv, tests/seams/module_map.json (new names only)
Produces:    - `Setting.description: str`, one line per setting, exactly these texts (user-approved):
             - TARGET_LANGUAGE: Language messages are translated into (a code like en, ja, zh-cn).
             - BATCH_WINDOW_SECONDS: Collects a channel's messages into one call until it's quiet this long.
             - MAX_BATCH_AGE_SECONDS: Sends a busy channel's batch anyway once it's this many seconds old.
             - API_CALL_INTERVAL_SECONDS: Minimum seconds between two model calls, across all API keys.
             - ASK_DAILY_LIMIT: How many /ask questions each person gets per day (resets 00:00 UTC).
             - OUTPUT_MODE: Post translations under each message, or all in one channel.
             - TRANSLATIONS_CHANNEL_ID: Where translations go when OUTPUT_MODE is dedicated_channel.
             - MAX_CONTEXT_TOKENS: Size limit for one model call (about 4 characters per token).
             - DETECTION_TARGET_CONFIDENCE: Sensitivity, 0-1: higher translates more messages, lower fewer.
             - MIN_TEXT_LENGTH: Shorter messages aren't auto-translated (Chinese/Japanese/Korean exempt).
             - MAX_CONTEXT_MESSAGES: Earlier messages sent along with each one to explain it (0 = none).
             - TRANSLATION_NOTE_PERSONALITY: Tone of the explanation notes, e.g. "friendly". Empty = neutral.
             - ENABLE_REASONING: Let the model think before answering (slower, often better).
             - REASONING_EFFORT: How long the model thinks when reasoning is on: low, medium, high.
             - LOG_CHANNEL_ID: Channel for the bot's alerts (failed posts, API key problems).
             - FORCE_TRANSLATE_EMOJI: Reacting with this emoji translates a message. Empty = off.
             - a test: every setting has a description and len(key) + 2 + len(description) <= 100
             - `/config show KEY`: today's line, then "\n-# <description>"; `/config show` (all): each embed field's value
               gets the description on a second line in italics (check that Discord renders it; "-#" may not work in
               embed fields)
             - `/config set` refusal: today's "❌ Invalid value for `KEY`: ..." then "\n-# <description>"
             - the `key` option of /config show, set and reset becomes autocomplete: entries named "KEY: <description>",
               value KEY, filtered by the typed text (case-insensitive, on key or description), at most 25; a typed key
               that isn't a setting gets "❌ Unknown setting `<text>`." and changes nothing
Does NOT:    other commands; set/reset success replies; descriptions anywhere else
Shared:      config.py and admin.py with task 39 (39 only proposes there until 40 merges)
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-40` areas only in Owns; approval rows for the
             /config command snapshot citing the decisions.md 2026-12-18 description lines


### Wave 3: tasks 41-44, one batch (tasks/bugs/INDEX.md "Wave 3"; decisions.md 2026-12-18 W3-1..W3-10)
Every group reads tasks/wave-brief.md and, per finding, its entry in tasks/findings/<AREA>.md and its section in
tasks/bugs/wave3-recheck.md (current location and the corrected fix idea, which overrides the finding's Fix idea).

### Task 41: 3/A bot core   [owner]
Model:       opus
Owns:        translatebot/bot/core.py, translatebot/api/client.py, tests/pin/BT/**, tests/multi/test_isolation.py and
             tests/regress/test_ms_1_*.py (the `_posts` references only), tests/regress/test_bt_*.py (new),
             in tests/hunt/BT/** only the tests of BT-10, -11, -12, -14, -15, -16, -17, -18, -19, -20
Produces:    BT-10, BT-11, BT-12 (W3-10), BT-16, BT-17, BT-18 (W3-7), BT-19, BT-20; W3-1: the bot never deletes a
             translation post (remove `_delete_posts` and the `_posts` map; deleted messages still drop their waiting
             requests); BT-14 and BT-15 hunt tests are removed or rewritten to pin W3-1 (list which)
Does NOT:    stores, commands, text.py, config.py
Shared:      on_guild_remove: this task leaves its `auth.revoke` as is; task 42 adds a separate listener for the rest of
             ST-18. BT-18's shutdown and BT-20's session close both go in `close()`.
Done-check:  each listed hunt test passes without its marker (BT-14/15 as noted); `check` PASS; `check-scope --label
             task-41` areas only in Owns

### Task 42: 3/S stores and cleanup   [owner]
Owns:        translatebot/stores/*.py, translatebot/cache.py, translatebot/commands/moderation.py,
             translatebot/commands/__init__.py (registering the new module only), translatebot/bot/forget.py (new),
             tests/pin/ST/**, tests/pin/CM/test_glossary_moderation.py, tests/regress/test_st_*.py, test_cm_11_*.py,
             test_cm_14_*.py (new), tasks/approved-changes/task-42.tsv; in tests/hunt/** only ST-14, ST-16, ST-18,
             CM-11, CM-14
Produces:    ST-14, ST-16, CM-11; ST-18 per W3-4/W3-5: each store gets the methods to forget a guild / a channel;
             bot/forget.py registers listeners (bot.add_listener) for guild remove, channel delete, thread delete and
             startup (servers no longer joined; expired mutes); CM-14 per W3-8 ("follow server" choice +
             `AutoTranslateStore` clear; command snapshot row)
Does NOT:    bot/core.py (its on_guild_remove keeps auth.revoke; yours deletes everything else, activation included
             through the auth store's method)
Shared:      see task 41
Done-check:  as task 41, label task-42

### Task 43: 3/C commands   [owner]
Owns:        translatebot/commands/translate.py, translatebot/commands/apikey.py, translatebot/commands/ask.py,
             tests/pin/CM/test_translate.py, tests/pin/CM/test_admin_apikey.py (apikey tests only), tests/pin/CM/test_ask.py,
             tests/regress/test_cm_12_*.py, test_cm_13_*.py, test_cm_15_*.py, test_new_1_*.py (new);
             in tests/hunt/CM/** only CM-12, CM-13, CM-15
Produces:    CM-12, CM-13, CM-15; NEW-1 per W3-6 (the reply text only)
Shared:      none
Done-check:  as task 41, label task-43

### Task 44: 3/M small fixes   [orchestrator, small]
Owns:        translatebot/config.py (_force_emoji, _optional_id), translatebot/text.py (_clean_for_detection),
             tests/pin/TX/**, tests/regress/test_tx_17_*.py .. test_tx_19_*.py; in tests/hunt/TX/** only TX-17, -18, -19
Produces:    TX-17 (W3-9), TX-18, TX-19


### Task 45: /apikey reset   [orchestrator, small]   (after the wave-3 merge: client.py and apikey.py are in tasks 41 and 43)
Produces:    `/apikey reset name:<key>` (owner only, key picker like remove): clears cooldown_until, strikes, disabled_reason
             and alerted, keeps calls/failures/last_error; wakes anything waiting for a key; "✅ API key `<name>` is ready
             again."; unknown name: the same reply remove gives; command snapshot row (decisions.md 2026-12-18 reset line)


### Task 46: Word check, /stats counters, /askusage   [orchestrator, small]
Decisions:   decisions.md 2026-12-21 W4-D1..W4-D4; measurements in tasks/proposals/detection/RESULTS.md (2026-12-21)
Produces:    - text.py: the word check after lingua (_reads_as_target); DETECTION_WORD_MARGIN replaces
               DETECTION_TARGET_CONFIDENCE (retired like LANGDETECT_CONFIDENCE_THRESHOLD); requirements.txt: wordfreq
             - StatsStore: api_calls_today / api_calls_day, not_needed; /stats shows them
             - AskConfigStore: total_counts, total_since; `/askusage` (owner only)
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-46` areas explained


### Task 47: Detection score, short messages   [orchestrator, small]
Decisions:   decisions.md 2026-12-21 W4-D5, W4-D6; measurements in tasks/proposals/detection/RESULTS.md (task 47), fit.py
Produces:    - text.py: _foreign_score replaces the word check (_reads_as_target); _short_text_language for text under
               MIN_TEXT_LENGTH; the word lists of _COMPARED_LANGUAGES load with the detector
             - DETECTION_SENSITIVITY replaces DETECTION_WORD_MARGIN (retired like the settings before it)
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-47` areas explained


### Task 48: /postlock   [assistant, small]
Decisions:   decisions.md 2026-12-24 W5-D1..W5-D6
Produces:    - stores/guild.py: PostLock, PostLockStore (post_locks.json)
             - bot/post_lock.py: PostLocks (`enforce` runs first in on_message, so a deleted message is never queued for
               translation), HeldMessages, the notice and its button (registered in setup_hook, so it survives restarts)
             - commands/postlock.py: `/postlock`, the panel; bot/forget.py also forgets post locks
             - tests/postlock: on the fakes, and through the real discord.py with only the network cut off
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-48` areas explained


### Task 49: Forums that lock new posts, silent messages in locked posts   [assistant, small]
Decisions:   decisions.md 2026-12-28 W5-D12
Produces:    - stores/guild.py: PostLockStore.auto_forums, set_auto_forums (`auto` in post_locks.json)
             - bot/post_lock.py: PostLocks.lock_new (after `enforce` in on_message), is_locked; the notice is silent
             - bot/core.py: translations and answers to a reaction are silent in a locked post
             - commands/postlock.py: the second forum menu
Done-check:  `check` PASS; `check-seams` PASS; `check-scope --label task-49` areas explained

---

## Fixtures and stubs
- `fixtures/data/*.json`: one file per store, in the exact Data shapes above.
  - Guilds 111 and 222 are both activated.
  - 111 has channel overrides, a glossary, opt-outs, a lock and mutes (one indefinite, one expiring 2100-01-01).
  - 222 has auto-translate off with one channel on.
  - Owner user 100; users 201–205.
  - Two API keys, both pointing at the closed port `127.0.0.1:9`.

  Used by `tests/conftest.py` and by check-scope.
- `fixtures/env.test`: token, password and owner for tests; every setting at its default.
- `fixtures/golden/`: frozen copies of both, for tests with hand-computed numbers. Nothing regenerates it.
- Stubs: every module in the module map except `config.py` is a stub re-exporting from `translatebot/_legacy.py`.
  `_legacy.py` is the original minus its config section, and it imports `translatebot.config`, so there is one
  `cfg` even in mixed states. Tasks 1–3 replace the stubs; task 5 deletes `_legacy.py`. `tests/fakes/__init__.py`
  and `tests/fakes/fixtures.py` are stubs for task 4.
- `tasks/findings/split-notes-kickoff.md`: kickoff's own notes (the `tl` detection of Indonesian; `_text` never
  called; an over-long stats language label).

## Seam checks (`tests/seams/test_seams.py`)
- `test_module_map`: every name is at its mapped module, and once the stub is gone it is *defined* there
  (`__module__`), not re-exported (tasks 1–3 ↔ every consumer).
- `test_single_config_objects`: one `cfg`, `logger` and `SETTINGS` across modules (all tasks).
- `test_stores_read_data_dir_at_construction`: the `DATA_DIR` contract (task 1 ↔ tests and task 4).
- `test_entrypoint_and_registration`: `main.py` → `app.main`, and `register_commands(bot)` registers all 23 (task 3 ↔ orchestrator).
- `test_bot_store_attributes`: the `TranslateBot` attributes the commands use (task 2 ↔ task 3).

## Batches
- **Batch 1: tasks 1, 2, 3 and 4 in parallel.**
  - Their files are disjoint. Each splitter builds against the other tasks' stubs, and all stubs share the one real `config.py`.
  - Verified by review: no `isinstance` or `except` relies on a class identity that crosses tasks.
  - Merge order 1 → 2 → 3 → 4. After each merge: `check`, `check-seams`, `check-verbatim`, `check-scope` (must stay `UNCHANGED`).
- **Batch 2: tasks 5, 6, 7, 8 and 9 in parallel.**
  - Task 5 touches only `_legacy.py` and one test file; the cleaners own disjoint code files.
  - `config.py` passes from the orchestrator to task 6.
  - The batch pauses once for the user to answer the cleanup proposals (all areas in one message). Approved ones are applied, then the batch merges.
  - If the user hasn't answered when everything else is ready, the preserving work merges and the approved items become a follow-up task.
  - After the merge I'll ask you to move the `baseline` tag to the cleaned code, so the hunts' `check-scope` compares against it.
- **Batch 2b: tasks 15 and 16 in parallel** (menu rework, decisions.md 23–27), after the batch-2 merge and before the hunts.
- **Batch 3: tasks 10–14 in parallel.**
  - Hunters write only their own test, probe and findings files. Task 14 writes one document.
- **After batch 3 (stop for the user):**
  - I reconcile the spike with the findings marked `Multi-server: yes`.
  - Then we triage together. My recommendation: `/wave` 1 fixes the confirmed crash, data-loss and security findings
    first; the multi-server findings fold into the multi-server work; the approved proposal becomes contract v2,
    and its tasks are added here.

## Risks
- **The split silently changes behaviour** (an import that captures a value instead of the shared object, or a closure
  that loses a name).
  - Mitigation: `check-verbatim` (proven on a dry run: a faithful move gives OK, a one-word edit gives a one-line diff).
  - Also: pyflakes-clean gate, module-map identity and single-object seams, contract snapshots, and `check-scope`
    against `baseline`.
- **Cleanup changes behaviour while "only refactoring".**
  - Mitigation: pin tests written and committed before any edit; check-scope must stay `UNCHANGED`; the verifier reads each refactor commit.
  - Deletions and behaviour changes need your yes.
- **Weak probe coverage** of the bot loop and commands for `check-scope`. Mitigation: task 4's flow tests plus the cleaners' pin tests and probes.
- **Slash-command re-sync:** any change to a command payload makes the live bot re-sync on its next start. The command snapshot catches it.
- **Live secrets:** `.env` and `data/api_keys.json` hold a real token and keys. They are git-ignored; agents never start the bot and never import the package outside the test scripts.
- **Hunter noise.** Hunters can report false positives. Mitigation: the confidence field, xfail tests with
  `raises=AssertionError` as proof, the area rule against duplicates, and triage with you before `/wave`.
- **Fakes drift from discord.py.** Mitigation: task 4 proves the fakes end to end through the real code paths; gaps are recorded as fake gaps.
