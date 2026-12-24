# tests/fakes: offline Discord and model API (task 4)
Fixtures (any test folder): `fake_model` (running server), `fake_discord` (standard world), `flow_bot` (`make_bot()` +
both attached, keys at `fake_model` with interval 0, `BATCH_WINDOW_SECONDS` 0.01, `API_CALL_INTERVAL_SECONDS` 0,
`setup_hook` run so the dispatcher is live; closed after). Examples: `tests/flow/`.
```python
async def test_x(flow_bot, fake_discord, fake_model):
    fake_model.translations("Hello", source="de")              # batch reply: item 0 -> "Hello"
    ch, frieda = fake_discord.channels[3001], fake_discord.member_of(111, 206)
    await fake_discord.say(ch, frieda, "Guten Morgen, wie geht es euch allen?")   # on_message
    [post] = await fake_discord.until(lambda: ch.sent)          # Sent records; or: await fake_discord.settle()
    i = await fake_discord.command("translate text", fake_discord.interaction(frieda, ch), text="Danke")  # i.last.ephemeral
```
**Standard world** (mirrors `fixtures/data`). Bot user 900 (`guild.me`). Users 100 Owner (bot owner), 201 Ana (opted out in
the ignored notme.json), 202 Ben (locked there), 203 Chen (muted forever in 111), 204 Dara (muted to 2100 in 111), 205 Mod
(administrator, owner of every guild), 206 Frieda (no state). Guild 111 Alpha (activated; auto on): 3000 general,
3001 translate-on, 3002 translate-off, public thread 3100 in 3000. Guild 222 Beta (activated; auto off): 4000
general, 4001 translate-on. Guild 333 Gamma (not activated; members 100, 205, 206): 5000 general.
**Build** (`FakeDiscord()` is empty; `.standard()` fills it): `user(id, name)`, `guild(id, name, owner_id=)`,
`member(guild, user_or_id, name, admin=, nick=, permissions=)`, `text_channel(guild, id, name)`, `forum(guild, id, name)`,
`role(guild, id, name, members=[ids])`, `thread(parent, id, name, private=, archived=, members=[ids], owner_id=)`, `message(channel, author, text, reply_to=)` (history
only, no event), `interaction(user, channel=None, permissions=None)` (channel None = DM). Lookups: `guilds`,
`channels`, `users` dicts, `member_of(guild_id, user_id)`, plus the real `guild.get_member/get_channel_or_thread`.
`attach(bot, model=)` routes `bot.get_channel/fetch_channel/get_partial_messageable/get_guild/get_user/fetch_user`
to the world; these are the only way in: bot code that reads `bot.guilds` or other lookups needs attach() extended.
`start()` runs `setup_hook`; `stop()` closes the bot and cancels every task begun since start() (`flow_bot` does all).
**Events** (await the handler directly, so exceptions reach the test): `say(channel, author, text, reply_to=)`,
`edit(message, text)`, `delete(*messages)` (raw single or bulk event), `react(message, member, emoji="🌐")`.
**Commands**: `command("stats" | "glossary add", interaction, **options)` checks option names, required
options, choices (plain values become `Choice`), min/max, 6000-char strings; then runs the callback. If it raises,
the tree's error handler answers (as in production), `interaction.error` keeps it and it is re-raised unless
`reraise=False`. `context_menu("Translate", interaction, message)`; `autocomplete("apikey remove", "name", i, "k")`.
**What was sent**: `Sent(kind, target, content, embeds, ephemeral, message, extra)`; `.embed`, `.text` (all text).
kind: message (channel.send / reply), dm, response, defer, followup, edit (edit_original_response), reaction, delete. `fake_discord.sent` (all,
in order), `channel.sent`, `channel.messages` (history incl. the bot's posts), `user.dms`, `interaction.sent`,
`.replies` (no defer), `.last`, `interaction.response.deferred_ephemeral`, `message.reactions_added`, `.deleted`.
`ephemeral` is what users see: a first followup after `defer()` inherits the defer's flag (requested flag in `extra`).
Non-ephemeral answers also become channel messages. Over-limit embeds/content, empty fields or messages raise
`HTTPException` 400; a followup before any response `NotFound`; a second response `InteractionResponded`.
**Failures**: `obj.raise_on["send"] = forbidden()` (also `not_found()`, `http_error(status)`) on channels
(`send`, `fetch_message`, `history`, `fetch_member`), messages (`add_reaction`, `delete`), users (`send`), guilds
(`fetch_channel`, `fetch_member`), interactions (`response.send_message`, `response.defer`, `followup.send`).
Permissions: members get `MEMBER_PERMISSIONS`; admins and guild owners get all; `channel.overrides[user_id] = Permissions(...)`.
**Model** (`fake_model`): `reply(text, status=, retry_after=, body=, delay=, times=)`, `reply_json(obj)`,
`translations(*texts, source=)`; then `handler(request)` if set (`echo_translator(prefix)` answers any batch or
single). Unscripted requests get 500 and fail the test (`strict = False` to allow). `requests[i]`: `.api_key`,
`.body`, `.system`, `.user`, `.payload` (user JSON). `attach(bot, interval=)` points `bot.keys` here (memory only);
`url` is what `/apikey add` takes. Only paths ending `/chat/completions` answer (others 404).
**Waiting**: `await until(predicate, timeout=3)`; `await settle()` = for 50 ms no task newer than `start()` and
`fake_model.in_flight == 0` (model server's own connection tasks ignored; a dispatcher waiting on a cooldown is idle).
**isinstance checks in translatebot** and how they hold: `discord.abc.Messageable` (context.gather_context,
bot.core notify_log_channel / on_raw_reaction_add / _post_translations, commands.helpers._readable_channel):
FakeTextChannel and FakeThread subclass `discord.TextChannel` / `discord.Thread`. `discord.Member`
(commands.helpers.is_admin, _readable_channel): FakeMember subclasses it. Message, User, Guild fakes subclass the
real classes too; FakeInteraction is plain (never checked). `app_commands.TransformerError` (the tree error
handler): only Discord's transformers raise it; call `bot.tree.on_error(interaction, error)` yourself.
**Fake gaps**: no HTTP timeouts (the client's 90 s timeout); `default_permissions`, transformers (e.g. a member
who left) and the 3 s answer deadline are not enforced; the bot's own posts and deletes fire no events back;
`history(around=)`; DMs return None; `Thread.fetch_member` returns the Member, not a ThreadMember; message edits
by the bot (`Message.edit`) are not modelled. A real attribute the fakes never set raises AttributeError.
