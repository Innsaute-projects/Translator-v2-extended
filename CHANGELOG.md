# Changelog

The bot started as one big `main.py` file: every command, every fix and every setting lived in one place, it worked in one server at a time, and it had known crashes, data-loss risks and wrong translations that nobody had written down. Since December 2026 it has been rebuilt as a proper package. It now runs safely in several Discord servers at once, each with its own settings, has a cleaner command menu, a much larger set of fixed bugs, better language detection and a clearer way to manage API keys. The original single file is kept under the git tag `baseline-original`.

## Phase 1: Splitting the bot into a package (4-5 Dec 2026)

- The bot's code was split into small modules (settings, text handling, prompts, caching, context, stores, API client, bot events and commands). `python main.py` still starts it the same way.
- Behaviour was kept the same on purpose: this phase did not fix bugs. Bugs found along the way were written down for later.
- Test tooling was added: offline fake Discord and fake translation-model servers, so the whole bot can be tested without touching real servers, a real API or the live `.env` file.

## Phase 2: Readability cleanup (5 Dec 2026)

- Long functions were broken into named helpers, repeated permission checks were folded into one helper, and comments and docstrings were added to explain the why.
- Unused leftovers were removed. Behaviour stayed the same; any change that altered behaviour went to the owner for approval first.
- Small behaviour changes were approved one by one from a proposal list: for example, on/off settings accept only clear on/off words (a blank one is refused in `/config`), and the alert about a channel the bot can't post in goes out at most once per channel every 10 minutes.

## Phase 3: Menu rework (5 Dec 2026)

- `/translateto` was dropped; its options now live in `/translate`.
- Glossary commands are grouped: `/glossary add`, `/glossary remove`, `/glossary list`.
- `/translatelock` was dropped. Mute and unmute moved under `/autotranslate`: `/autotranslate server`, `channel`, `mute`, `unmute`, `list`.
- `/notme` was removed. Auto-translation is meant to cover everyone.
- `/ask` and `/askreset` stayed. `/askallow` gained a permission for the system prompt, so people you allow can change their own `/ask` prompt. `/stats` and `/status` stayed separate.
- Why: the owner wanted fewer, grouped commands, and auto-translation to cover everyone rather than an opt-out per person.

## Phase 4: First bug hunts (5 Dec 2026)

- Four areas of code were read closely for crashes, wrong results, data loss, abuse and cross-server leaks: model-reply parsing and config (20 findings), stores (18), bot core (20), and commands (17). Each finding has a test that shows the bug. Nothing was fixed in this phase; the findings became the wave lists below.

## Phase 5: Wave 1, safety fixes (15 Dec 2026)

Fixed crashes, data-loss and security problems that did not depend on the multi-server design.

- **Settings from `.env`:** a value like `${OTHER}` is no longer expanded from other settings. `nan` and `inf` are refused as numbers. A malformed number or ID list in `.env` no longer crashes startup with a bare traceback; the bot names the bad setting and stops cleanly.
- **Saved data:** a damaged entry is skipped and logged instead of wiping the whole file. Whenever anything is dropped, the original file is first copied to `<name>.<time>.bad`, so nothing is lost silently. Data folders are created on first save, a file saved with a UTF-8 byte-order mark loads correctly, and every data file is written readable only by the bot's user.
- **Failed saves are visible:** a command whose change could not be saved to disk still answers, with the added line "Couldn't save to disk: this lasts until the bot restarts."
- **API key details:** the secret is no longer shown in logs or debug output. A "retry later" wait from the model service is capped at 10 minutes, so a bad value cannot freeze a key for ever. A malformed model reply can no longer crash the bot.
- **`/ask` errors:** a failed `/ask` now says "Request failed. The details are in the bot's log." instead of showing raw error text.
- **Mute durations:** a mute must be between 1 second and 365 days, or left empty for an indefinite mute. Anything else gets a clear message.
- **`/ask channel_history`:** it now needs the asker to be able to read that channel's history, and it refuses otherwise. A chat message can no longer close the history block early and inject text.
- **Private threads:** `/translate message` and `/translate range` no longer crash on links into private threads.
- **Shared translations channel:** when a shared translations channel is set, a mod can now exclude specific channels with `/autotranslate exclude channel:<channel> on|off`. Excluded channels post their translations in themselves. Private threads always keep their translations in themselves. This replaced a permission check the owner did not want.

## Phase 6: Multi-server build (17 Dec 2026)

The bot can now work in many servers at once, each with independent settings. Before this, one server's settings applied everywhere.

- **Per-server settings:** `/config show`, `/config set` and `/config reset` change settings for one server. Server owners, Administrators and the bot owner may change them. Batching settings (`BATCH_*`) and `MAX_CONTEXT_MESSAGES` are per server. Bot-wide settings that a server overrides cannot be changed in a way that breaks that server's overrides.
- **Auto-translate channels:** the old `WATCHED_CHANNEL_IDS` setting was dropped; its channels moved into `/autotranslate channel` per server.
- **Translations channel down:** if a server's translations channel cannot be reached, translations post in the source channel and an alert goes out.
- **`/translate` limits:** one 5-second cooldown per user covers reactions, edits, `/translate text` and `/translate message`, so spamming cannot run up the bill. A server can have at most 2 range requests queued, out of the 3 the bot allows overall.
- **Ignored users:** messages from users listed in `IGNORED_USER_IDS` are never translated, on every path: new messages, edits, reactions and `/translate`.
- **`/ask` quota:** each user gets a daily `/ask` limit, `ASK_DAILY_LIMIT` (default 20). The owner can set a different limit for one user with `/askallow daily_limit`. `/ask` is bot-wide and managed by the owner.
- **Glossary:** each server's glossary holds up to 100 terms of up to 50 characters each. The list is paged. Adding or removing terms needs the server to be activated.
- **Settings kept when leaving:** a server's settings stay on disk if the bot leaves it (this later changed; see Phase 12).
- **Memory of recent messages:** one shared memory for all servers, sized by the new `.env` setting `MAX_TRACKED_MESSAGES` (default 5000).
- **Cache size:** `CACHE_MAX_CHARS` default raised to 8,000,000.
- **Isolation tests:** a test suite runs two servers side by side and checks that nothing leaks between them.
- Why: the owner expected more servers, and with one set of settings a change in one server changed all of them.

## Phase 7: Wave 2, wrong-result fixes (18 Dec 2026)

- **Language labels:** the model's language names are normalised to one code. Unrecognised names show as "unknown". Old stats rows are merged into the new codes once, on load.
- **Skip marker:** only an exact `SKIP` means "do not translate". Anything else the model writes is treated as a translation.
- **Mismatched replies:** if the model returns an item with no matching entry, that item fails instead of being mis-assigned. If the model numbers its items from 1 instead of 0, the bot shifts them back, so no message gets another message's translation.
- **Links in `/translate`:** message links are matched properly, including links wrapped in `<...>` and links with `?` query text. Plain text ending in digits is no longer taken as a message ID.
- **Edits:** if a message is edited several times while queued, only the latest text is translated and posted.
- **Usage counts:** the "API calls" count in `/stats` counts only requests actually sent, on every path.
- **`/translate range`:** links from two different channels get "Both messages must be in the same channel." and nothing is translated.
- **`/ask` charging:** a failed `/ask` gives its daily use back and is not stored in the chat history. An `/ask` that got an answer counts, even if showing it then fails.
- **Blank system prompt:** a blank `/ask` system override falls back to your saved prompt or the default.
- **Alerts:** if a server's own log channel cannot be reached, the alert is written to the console only. It is not sent to another server's channel.
- **`/config show`:** a channel setting that just follows the bot-wide value shows as "(hidden)" to everyone except the bot owner.
- **Log lines:** each log line used to print twice; now it prints once.
- **Context trimming:** trimming now counts the length of the formatted line, so the context stays within its budget.
- Not fixed: a translation embed going over Discord's size limit (BT-5). Discord messages are at most 2000 characters, far below the embed limit, so it was left as is.

## Phase 8: Prompt redesign: chat transcripts (18 Dec 2026)

- The model now receives each channel's recent messages as a transcript in time order, so it can follow the conversation instead of translating lines in isolation.
- Every message names its author as "server name/username", for example "Half_Redacted/innsaute". The model is told the format.
- The target language is written with its name and code, for example "English (en)", in both prompts.
- A reply carries only the message it replies to, not a whole chain.
- Gaps in the transcript show as "... N more messages ...", counted up to "50+".
- Messages from ignored users appear as context only, marked as ignored, and are never translated.
- Context is never trimmed to fit. If a message does not fit in one call it goes into the next call. A single message whose own context is too large is sent alone, and the log notes it.
- The SKIP example in the prompt was changed from "fr" to "ong" (a slang word that should be left alone).
- Why: the old format repeated the same context lines for every message in a batch, never said who wrote the message being translated, and gave the target language as a bare code.

## Phase 9: Better language detection with lingua (18 Dec 2026)

- Language detection moved from langdetect to lingua, with all its languages at high accuracy. A message counts as foreign when lingua's top language is not the server's target and its confidence in the target is below `DETECTION_TARGET_CONFIDENCE`.
- Short English messages are no longer called foreign, and Indonesian is no longer read as Tagalog. Chat shorthand such as "brb" and "tbh" is ignored when guessing the language.
- Chinese, Japanese and Korean messages are no longer dropped for being short. They pass the length check when they have at least 2 Han, kana or Hangul syllable characters; single-character reactions and jamo-only laughter such as "ㅋㅋㅋ" are still filtered.
- Text with letters but no detectable language (for example Kannada or Khmer) counts as foreign with the code "unknown".
- The owner accepted the extra memory cost (see Things to know).
- Why: the old detector got short messages and similar languages wrong often enough to matter.

## Phase 10: Setting descriptions (18 Dec 2026)

- Every setting now has a one-line description. `/config show` shows the description with each key, and a refused `/config set` says what the setting is for.
- The key picker in `/config` shows entries like "KEY: short text", so you can see what each setting does before choosing it.
- The owner reviewed and reworded the descriptions for `BATCH_*`, `ASK_DAILY_LIMIT` and `DETECTION_TARGET_CONFIDENCE`.
- The permission check for `/config` now runs before the key lookup, so people without permission learn nothing about which keys exist.

## Phase 11: Dead-code cleanup (18 Dec 2026)

- Unused functions, constants and helpers were removed after the owner approved each one, item by item. For example `MAX_LANGUAGE_LABEL`, `SETTING_SCOPES` and an unused display helper are gone.
- `/stats` moved out of the glossary module into its own module.
- The one-time `.env` migration code was held back on purpose (see Things to know).

## Phase 12: Wave 3, abuse, UX and cleanup fixes (18 Dec 2026)

- **Translations are never deleted by the bot.** If someone deletes or edits the original message, the translation stays up. Requests still waiting to be translated for a deleted message are dropped. (Requested by the owner, so memorable translations are not lost.)
- **Leaving a server clears its data.** When the bot leaves a server or is kicked, its settings, auto-translate channels, exclusions, glossary, mutes, stats and activation are deleted. At startup, a server the bot is no longer in is marked, and its data is deleted only at a startup at least 7 days later. This grace period protects against a server that is briefly unreachable.
- **Deleted channels are cleaned up.** A deleted channel or thread loses its auto-translate entry and its exclusion, and any server setting that names it (translations or log channel) is cleared. A deleted translations channel also clears that server's output-mode override.
- **Expired mutes** are dropped at startup.
- **No keys left:** removing the last API key now says "No keys left: nothing is translated until you add one; messages sent meanwhile are skipped." Before, it said translation was "paused", but messages queued at that moment were dropped.
- **Restart message:** people waiting for a translation when the bot shuts down get "The bot is restarting; try again in a minute."
- **`/autotranslate channel`** gained a third choice, "follow server", so a channel can simply follow the server setting.
- **Thread replies:** "follow server" on a thread replies with what the thread now follows.
- **`FORCE_TRANSLATE_EMOJI`** must now be exactly one emoji (flags, skin tones and custom server emoji included), or empty. Anything else is refused with "must be a single emoji".
- **Repeat reactions:** reacting to a message that is already translated with the same settings does nothing, silently.
- **Stores:** removed servers and channels are forgotten properly, the cache respects its size limit, expired mutes are cleared, and list lines are tidier.
- Not changed: the `/translate language` option stays free text and is passed to the model as typed. This was checked and is not a bug.
- Two bugs about edits and deletes removing translations no longer apply, because translations are now never deleted.

## Phase 13: /apikey reset (18 Dec 2026)

- New `/apikey reset name:<key>` command for the bot owner only. It clears that key's cooldown, rate-limit count and disabled state at once, and keeps its call and failure counters. The reply is "API key `<name>` is ready again."
- Not included: a richer key status view, which was considered but not chosen.

## Phase 14: Fewer wasted calls (21 Dec 2026)

- When lingua calls a message foreign, the bot now also checks its words against word lists. If they are at least as common in the server's language as in the language lingua guessed, the message is left alone. lingua only knows letter patterns, so typos, slang and names ("thnaks bro", "wassup gang") used to be sent for translation.
- `DETECTION_WORD_MARGIN` (default 0, between -3 and 3; higher translates more) replaces `DETECTION_TARGET_CONFIDENCE`. The old setting could not tell short foreign messages from English slang: values low enough to stop the slang also hid real Spanish, French, German, Italian and Tagalog messages.
- `/stats` also shows today's API calls and "Nothing to translate": messages that were sent for translation but didn't need it.
- New `/askusage` command for the bot owner: how often `/ask` was used, in total and per user, DMs included.

## Phase 15: Better language detection (21 Dec 2026)

- lingua's confidence and the word lists are now weighed together in one score. Before, the word check could overrule lingua, which hid real foreign messages. On held-out tweets, English sent for translation by mistake fell from 14 to 4 of 714, and missed foreign messages from 171 to 97 of 2,362.
- Messages under `MIN_TEXT_LENGTH` are no longer all skipped: one is translated when none of its words are English (or the server's language) and another language uses all of them often ("merci", "danke").
- `DETECTION_SENSITIVITY` (default 0, between -3 and 3; higher translates more) replaces `DETECTION_WORD_MARGIN`.

## Phase 16: Post locks (24 Dec 2026)

- New `/postlock` command. Used inside a forum post, it opens a private panel where the person who made the post can lock it and pick people and roles who may still write. Everyone else's messages are deleted.
- The server owner and administrators choose the forums where this is possible, in the same panel. None is allowed at first. They can also lock or unlock anyone's post there.
- A locked post holds one notice with a button. Whoever had a message deleted can press it within 5 minutes to get their text back, visible only to them. If the notice got buried, it moves to the bottom the next time a message is deleted. If someone deletes the notice, it stays gone; turning the lock off and on brings it back.
- Why a button: Discord lets a bot send "only you can see this" messages only as the answer to a command or a button, never to someone who just typed a message.
- The post's creator, the server owner, administrators and bots can always write. Moderator permissions such as Manage Threads don't count. Files are not kept, only text. A deleted message is not translated.
- The bot needs View Channel, Manage Messages and Send Messages in Posts in those forums. If it later loses one it needs, the log channel is told.

## Phase 17: Reactions always answer (25 Dec 2026)

- A translate reaction that gets no translation now says why, as a reply that pings nobody: nothing to translate, no text in the message, or the translation failed.
- Mixed-language messages are no longer thrown away because the model labelled them as English. This applies to every translation someone asks for: the reaction, the Translate menu and `/translate`.
- The model is told not to skip anything someone asked for unless it is already entirely in the target language.
- `/translate range` lists every message of the range, and says so where one has no translation.
- Locked posts: messages from before the lock stay, but editing one no longer makes the bot post a new translation in the post (unless its author may write there).
- A reaction is also answered when its message was edited meanwhile or the translation crashed. A "couldn't translate" answer disappears after a minute, and there is only one per message at a time.
- With a dedicated translations channel, "nothing to translate" and failure answers go there too, with a link to the message.
- Reacting to an image no longer uses up the 5 second cooldown.
- `/translate range`: a cut-off code block no longer swallows the lines after it, and a range of only ignored users says so.

## Things to know

**Settings**

- `DETECTION_SENSITIVITY` (default 0, between -3 and 3) replaces `DETECTION_WORD_MARGIN`, which had replaced `DETECTION_TARGET_CONFIDENCE` and `LANGDETECT_CONFIDENCE_THRESHOLD`. Stored per-server values of the old settings are dropped quietly.
- `TARGET_LANGUAGE` accepts every code it accepted before, plus 25 languages lingua knows (for example Latin, Esperanto, Malay, Irish, Yoruba).
- `WATCHED_CHANNEL_IDS` was removed; its channels moved into `/autotranslate channel` per server.
- `MAX_TRACKED_MESSAGES` (default 5000) is new. It sets the shared message memory for all servers.
- `ASK_DAILY_LIMIT` (default 20) is now a per-user daily limit for `/ask`; `/askallow daily_limit` sets a different one for one user.
- `CACHE_MAX_CHARS` default is 8,000,000.
- `FORCE_TRANSLATE_EMOJI` must be one emoji or empty.
- `MAX_MUTE_SECONDS` caps mutes at 365 days.
- `OUTPUT_MODE` and `TRANSLATIONS_CHANNEL_ID` are still read from `.env` into memory, though nothing uses them any more. They can be cleaned up later.

**Deploy notes**

- The `.env` migration (moving old `.env` settings into per-server settings) must run on the host before its code is removed. The removal is held back until the restructured bot has run on the host and `data/guild_config.json` shows `"migrated_env": true`. Do not remove the migration before that.
- Memory: lingua adds about 155 MB of RAM at worst and about 292 MB of disk. The host has 512 MB of RAM and 1 GB of disk, and the owner accepted this cost.
- `wordfreq` (the word lists) adds about 75 MB of disk and 15 MB of RAM, plus about 4 MB for each language in use, at most 10 at a time.
- Log lines used to print twice on the host console. This is fixed.

**Deliberately not fixed**

- BT-5: a very long translation embed. Discord messages are at most 2000 characters, so it stays far below the embed limit. The test is kept as a record.
- TX-15: the `/translate language` option is free text by design.

**Tags**

- The `baseline` git tag moved at each wave. The old positions are kept as `baseline-v2` through `baseline-v9`, and the original single file is `baseline-original`.

## Simpler posting rule (25 Dec 2026)

- **A reaction is public, a command is private.** Reacting with the force-translate emoji now posts the translation every time, also when one is already up (reused from the cache when possible). This replaces the silent "Repeat reactions" rule above.
- The 5 second cooldown is unchanged: a cached translation is not held back by it.
- A private translation (right-click Translate) no longer makes the bot post publicly when the author later edits the message.

## Forums that lock new posts (28 Dec 2026)

- `/postlock` has a second forum menu for administrators: every new post of the forums picked there is locked right away. The creator can still unlock it. Posts that exist already are not touched, and neither are posts made while the bot is off.
- In a locked post the bot now writes silently (its notice, translations and answers to a reaction), so people who follow the post are only notified of what the people allowed to write there post.
