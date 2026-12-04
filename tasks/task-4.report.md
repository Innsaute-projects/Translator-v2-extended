# Task 4 report: offline Discord fakes and flow harness
## Approach
Fakes subclass the real discord.py classes (Guild, TextChannel, Thread, Member, User, Message) with their own
`__init__`. Only HTTP methods are replaced (send, fetch_message, history, delete, add_reaction, fetch_*), so every
`isinstance` holds and the real properties run unchanged (mention, jump_url, created_at from snowflake ids,
display_name, guild.me/owner/get_channel_or_thread). Interactions are plain fakes that enforce Discord's response
rules. A `FakeDiscord` world drives the bot only through public seams (handlers, the command tree, setup_hook, bot.keys, cfg).
## Built
- `tests/fakes/discord_fakes.py`: fakes, `Sent`, `http_error/forbidden/not_found`, Discord payload limits (400);
  `interactions.py`: FakeInteraction / response / followup (ephemeral as users see it after a defer).
- `tests/fakes/world.py`: FakeDiscord: builders, `standard()` world, `attach(bot)`, `start/stop` (setup_hook),
  `say/edit/delete/react`, `command/context_menu/autocomplete` (validates options, runs tree error handler), `until/settle`.
- `tests/fakes/model.py`: FakeModel (aiohttp, 127.0.0.1 random port, scripted replies with status/Retry-After/body/delay,
  handler fallback, `echo_translator`, requests recorded, `attach(bot)`); strict about unscripted requests.
- `tests/fakes/fixtures.py`: `fake_model`, `fake_discord`, `flow_bot`; `__init__.py` re-exports; README.md (58 lines).
- `tests/flow/test_flows.py` (11): the five required flows plus unactivated guild ignored, /password, reaction + delete,
  Translate context menu, settle/context, group/choice/autocomplete commands. `tests/flow/test_fakes.py` (8): the fakes.
## Checks
- First round: flow PASS x2, check PASS, scope UNCHANGED, pyflakes clean; no existing tests updated. Scope: tests/fakes/**, tests/flow/**, tasks/task-4.*, tasks/scope/task-4.txt.
- 429 numbers hand-computed: backoff min(60*2^0, 600)=60, cooldown max(Retry-After 5, 60)=60 s; asserted 55 < left <= 60.
## Assumptions
- Seams (accepted by main): attach() shadows discord.py lookups on the bot; flow_bot sets cfg timings and key intervals.
## Open issues
- Bot bug seen (CM, `commands.helpers._readable_channel`): private thread + user without manage_threads calls
  `channel.get_member`, which discord.Thread lacks: /translate with such a link raises AttributeError (confirmed with
  the fakes). Not fixed, no finding written. Fake gaps: end of tests/fakes/README.md.
## Review fixes (verify CONCERNS 3, then 1)
- stop() cancels and awaits every task begun since start(); settle() ignores aiohttp web_protocol tasks and waits on
  new `fake_model.in_flight`; attach(bot, model=). README: attach() is the only way in. New tests/flow/test_teardown.py
  (4). Fix 2: teardown test no longer counts the bot's tasks (only: one pending before stop, none after). flow PASS (23).
