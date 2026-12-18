# translator: Discord translation bot (translatebot/ package)

Project facts for every agent. The full contracts are in `plan.md`, section Contracts: read it before writing code and match it exactly. How to work (asking, logging, committing, waiting) is in your agent definition, not here, except the rule below, which binds every agent and the orchestrator.

- **No workarounds.** Fix the cause, everywhere it shows up. If the clean fix needs a frozen item changed, ask (log `question` with the change you propose); the user approves such changes readily. Never dodge the freeze with a narrower or unconventional patch. Frozen means guarded, not fixed in place: it exists so no change to those items slips in unnoticed; a deliberate, approved change is welcome. Choose the fix first as if nothing were frozen (the direct one a later reader would expect), then list the frozen items it touches and ask for them. A frozen item is never a reason to pick a different fix: if your reasoning reads "that would change frozen X, so the simpler route is Y", stop; that is the dodge, ask for X.

- **Who may change behaviour.** Split tasks (1-5) and bug hunts never change behaviour and never fix code: record a note or finding instead. Cleanup tasks change behaviour (including deleting unused code) only after the user approves the proposal.
- Never import `translatebot` or run Python on it outside `scripts/*.sh` and pytest: a bare import reads the live `.env` and `data/`.
- Runtime: Python 3.14.4, shared `.venv` (discord.py 2.7.1, aiohttp, lingua-language-detector, pytest + pytest-asyncio, pyflakes, vulture).
- Fresh worktree setup: `scripts/setup.sh`. Build: none. Tracked build output: none.
- Tests: `scripts/check.sh [path | -k expr]` prints failures and a final PASS or FAIL line; full output in `.check/last.txt`. It takes a machine-wide lock itself: run it in the foreground, never in parallel, and never run test groups any other way.
- Contract snapshots (commands, prompts, store shapes): a change needs a line in `tasks/approved-changes/task-N.tsv` (kind, scenario or *, exact item, decisions.md line).
- `scripts/check-scope.sh --label <name> [--base <ref>]` reports where behaviour changed against the baseline tag `baseline` (the original single-file main.py); it never fails.
- Nothing to wait on: there is no server. **Never start the bot** (`python main.py`): `.env` holds a live Discord token.
- Log: `scripts/log.sh <task number> <status> "<one line>"` (statuses are listed in the script).
- Units: durations in seconds; persisted expiries use `time.time()`, in-process cooldowns `time.monotonic()`; text budgets in characters.
- File tree: `translatebot/{config,text,prompts,cache,context,app}.py`, `stores/`, `api/`, `bot/`, `commands/`; `tests/` (fakes, flow, pin/<AREA>, hunt/<AREA>, seams, snapshots, diff); `fixtures/` (fake data); `data/` and `.env` (live, git-ignored, never read in tests).
- Where every name lives: `tests/seams/module_map.json`; constants and settings only there (mostly `translatebot/config.py`). Absolute imports; import the shared `cfg`/`logger`/`SETTINGS` objects, never copies.
- Tests are offline: build the bot with the `make_bot` / `data_dir` fixtures (tests/conftest.py); model replies come from the local fake server (tests/fakes), never a real API.
- Stubs at real import paths belong to the producing task. Consumers import the real path and never edit the stub.
- Split proof: `.venv/bin/python scripts/check-verbatim.py` (tasks 1-3). Dead-code candidates: `scripts/find-unused.sh`.
- Cleanup proposals and bug-hunt findings follow the formats in plan.md; a bug is shown by an `xfail(strict=True)` test marked `finding("<id>")`.
- Decisions the user made that are not in `plan.md` are in `decisions.md`. Read it before deciding anything it might already cover.
- Errors: as the original code does (log and continue in handlers, ephemeral ❌ replies to users). Logging: the `translate_bot` logger from config.
- Costly or public actions need the user's explicit OK first: paid API or model calls (use the fake model server to test), publishing, pushing, anything sent off this machine.
