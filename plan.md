# Plan: translator — restructure for bug-review waves, then multi-server

Goal: turn the single-file Discord translation bot (git tag `baseline`, 2,651-line `main.py`) into a
`translatebot/` package of small modules **without changing behaviour**. Give it an offline test harness, clean
it up for readability (deletions and behaviour changes only with the user's approval), hunt for bugs area by area to
feed `/wave`, and design per-server (multi-guild) configuration for approval.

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
- `scripts/check-scope.sh --label <name> [--base <ref>]`: the baseline tag is `baseline`. Writes `tasks/scope/<name>.txt` and never fails. The tag moves only with the user's explicit yes.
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
