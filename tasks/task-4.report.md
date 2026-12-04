# Task 4 report: offline Discord fakes and flow harness
## Approach
Fakes subclass the real discord.py classes (Guild, TextChannel, Thread, Member, User, Message) with their own
`__init__`. Only HTTP methods are replaced (send, fetch_message, history, delete, add_reaction, fetch_*), so every
`isinstance` holds and the real properties run unchanged (mention, jump_url, created_at from snowflake ids,
display_name, guild.me/owner/get_channel_or_thread). Interactions are plain fakes that enforce Discord's response
rules. A `FakeDiscord` world drives the bot only through public seams (handlers, the command tree, setup_hook, bot.keys, cfg).
## Built
- `tests/fakes/discord_fakes.py`: fakes, `Sent` record, `http_error/forbidden/not_found`, Discord payload limits (400).
- `tests/fakes/interactions.py`: FakeInteraction / response / followup (ephemeral as users see it after defer).
- `tests/fakes/world.py`: FakeDiscord: builders, `standard()` world mirroring fixtures/data, `attach(bot)`,
  `start/stop` (setup_hook), `say/edit/delete/react`, `command/context_menu/autocomplete` (validates options, runs
  the tree error handler on exceptions), `until/settle`.
- `tests/fakes/model.py`: FakeModel (aiohttp, 127.0.0.1 random port, scripted replies with status/Retry-After/body/delay,
  handler fallback, `echo_translator`, requests recorded, `attach(bot)`); strict about unscripted requests.
- `tests/fakes/fixtures.py`: `fake_model`, `fake_discord`, `flow_bot`. `tests/fakes/__init__.py` re-exports. README.md (58 lines).
- `tests/flow/test_flows.py` (11): the five required flows plus unactivated guild ignored, /password, reaction + delete,
  Translate context menu, settle/context, group/choice/autocomplete commands. `tests/flow/test_fakes.py` (8): the fakes.
## Checks
- `scripts/check.sh tests/flow` PASS twice in a row (19 passed). `scripts/check.sh` PASS (25 passed, 1 skipped).
- `scripts/check-scope.sh --label task-4`: UNCHANGED (tasks/scope/task-4.txt committed). pyflakes clean on my files.
- 429 numbers hand-computed: backoff min(60*2^0, 600)=60, cooldown max(Retry-After 5, 60)=60 s; asserted 55 < left <= 60.
- No existing tests updated.
## Scope
- Only tests/fakes/**, tests/flow/**, tasks/task-4.*, tasks/scope/task-4.txt (output of check-scope). Bot code untouched.
## Assumptions
- `attach(bot)` sets instance attributes for discord.py's lookup methods (get_channel, fetch_channel,
  get_partial_messageable, get_guild, get_user, fetch_user): the gateway cache is Discord's side, not translatebot internals.
- `flow_bot` changes cfg (BATCH_WINDOW_SECONDS 0.01, API_CALL_INTERVAL_SECONDS 0) and key intervals in memory (0); conftest restores cfg.
- Standard world adds user 206 (Frieda, no state), guild 333 (not activated) and channels 3000/3100/4000/5000.
- Event helpers await handlers directly (exceptions reach the test); `command()` re-raises after the error handler answers.
## Open issues / for other tasks
- Bot bug seen (CM area, `commands.helpers._readable_channel`): for a private thread and a user without
  manage_threads it calls `channel.get_member(...)`; discord.Thread has no get_member, so /translate with a private-thread
  link crashes with AttributeError (confirmed with the fakes; user gets the generic error). Not fixed, no finding file written.
- Fake gaps are listed at the end of tests/fakes/README.md (no HTTP timeouts, default_permissions/transformers not enforced,
  bot's own posts fire no events, DMs return None).
