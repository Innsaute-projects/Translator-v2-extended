# Wave index (orchestrator; one section per group; findings in tasks/findings/<AREA>.md)
Decisions: decisions.md lines dated 2026-12-15. A decision overrides a finding's Expected line.
Repro: each finding's `@finding("BH-…")` xfail test named in its entry (Repro line). BT-2 has none (see 1G).

## Wave 1 (safety): crash, data-loss and security findings whose fix does not need the multi-server design
Status 2026-12-15: all fixed and merged (tasks 18-25, last merge e4e154b); check 944 PASS + 48 xfail; scope 22 areas.

### 1A config loading (task 18)
- BH-TX-1 `${VAR}` in a /config value is expanded from other settings on the next .env load. Fix at the cause:
  `load_dotenv(ENV_FILE, interpolate=False)`. Decision: W7 (the live .env uses no `${…}`).
- BH-TX-2 the number parser accepts nan and inf. Reply "must be a finite number" through the existing
  "❌ Invalid value for `KEY`: …" path of /config.
- BH-TX-5 a malformed number or ID list in .env crashes at import with a bare traceback (absorbs CL-TX-7, whose
  Change text applies): the bad value keeps a usable default, `load_config()` lists the problem naming the
  variable, and startup stops as it does today for other problems (app.py exits 1).

### 1B stores (task 19)
- BH-ST-1 `data/` is never created: the first save creates the directory.
- BH-ST-2 an unreadable file is overwritten by the next save; BH-ST-4 one bad API key entry discards every key;
  BH-ST-5 key fields not type-checked; BH-ST-6 one bad guild entry discards a whole store. Decision W2, one rule
  for every store: skip and log each bad entry (or the whole file when it can't be read); when anything was dropped,
  copy the file at load time to `<name>.<YYYYmmdd-HHMMSS>.bad` (UTC) before any save can replace it.
- BH-ST-3 a UTF-8 BOM makes a file "corrupt": read with `utf-8-sig`.
- BH-ST-10 data files are world-readable. Decision W8: every data file is written mode 0600.
- BH-ST-17 `ApiKey` repr prints the secret: `field(repr=False)`.
- BH-ST-7, store half: a failed save is invisible. Interface (fixed here because task 25 builds on it):
  `JsonStore.unsaved: bool`, False at construction, set False by a successful `save()` and True by a failed one.
  Mutators keep their return values. `GuildAuthStore.authorize` logs "has been authorized" only after a successful
  save. The ST-7 hunt test is adapted to assert `store.unsaved`.

### 1C API replies (task 20)
- BH-TX-3 Retry-After inf or huge freezes a key and crashes the failure handler: a finite cooldown capped at
  `MAX_RATE_LIMIT_COOLDOWN` (parsing and the consumer in client.py `_record_failure`).
- BH-TX-6 pathological model replies crash `_extract_json` (RecursionError): unparseable means None / failed items.
- BH-BT-1 /ask failure replies show the raw exception. Decision W5: "⚠️ Request failed. The details are in the
  bot's log."; the exception goes to the log only (it already does through `_log_request_failure`).

### 1D mute duration (task 21)
- BH-TX-4 durations have no bounds. Merged duplicates: BH-ST-9 (huge duration crashes `MuteStore.mute`) and
  BH-CM-8 (/autotranslate mute accepts 0 or huge). Decision W1: more than 0 and at most `MAX_MUTE_SECONDS`
  (config.py, 365 days); a duration outside that gets "❌ Duration must be between 1s and 365d. Leave it empty to
  mute indefinitely."; a malformed one keeps today's "❌ Invalid duration format. Use e.g. `30m`, `2h`, `7d`.".
  Any digit count must be handled (Python refuses int() of more than 4300 digits). ST-9's store-level test
  is replaced by a test through the parser or the command (the cause is the parser).

### 1E /ask channel history (task 22)
- BH-ST-8 /ask `channel_history` reads history the asker may not read. Merged duplicate: BH-CM-2. Decision W6:
  without View Channel + Read Message History (`_can_read(interaction.permissions)`, helpers.py) the command
  answers ephemeral "❌ You need Read Message History in this channel to use `channel_history`." and calls nothing.
- BH-CM-3 a chat message can close the `<channel_history>` fence: exactly one closing tag can ever appear.

### 1F private threads (task 23; orchestrator, small)
- BH-CM-4 links into a private thread crash /translate message|range: `Thread` has no `get_member`; membership is
  checked with `fetch_member` only. The two pinned `..._with_attribute_error` tests change with the fix.

### 1G shared translations channel exclusion (task 24; after 1A–1F merge)
- BH-BT-2 dedicated-channel mode copies private channels into the shared channel. Not fixed by a permission check
  (user): mods exclude channels instead. Decisions: W4 detail, W4 contract changes, BT-2 lines.

### 1H failed-save notices (task 25; after 1G merge)
- BH-ST-7, command half. Decision W3: a command whose store change failed to save keeps its success reply plus the
  line "-# ⚠️ Couldn't save to disk: this lasts until the bot restarts." (uses `JsonStore.unsaved` from 1B).

## Not fixed in wave 1
- Multi-server build (needs D7 / Q1–Q12): BH-CM-1 (M2b), BH-BT-3 (M2a), BH-BT-4 (M2a), BH-BT-8 and BH-ST-15 (M2a,
  revision per server), BH-TX-20 (the design itself).
- Decided 2026-12-17 (decisions.md), to be placed with the multi-server build: BH-ST-11 (D1), BH-ST-12 / BH-CM-5 /
  BH-TX-11 (D2), BH-BT-13 (D3), BH-BT-9 / BH-CM-17 (D4); BH-CM-16 moot (Q3 option A); BH-TX-14 waits for D8 (wave 3).
- Wave 2 (wrong-result): TX-7, TX-8, TX-9, TX-10, TX-12, TX-13, ST-13, BT-5, BT-6, BT-7, CM-6, CM-7, CM-9, CM-10;
  plus a log-channel fallback
  (task 32 note: a server's own unreachable LOG_CHANNEL_ID drops the alert), and LOG-1 (new, 2026-12-17): every log line is printed twice, because app.py:19 `bot.run(TOKEN)` adds
  discord.py's own handler on top of config.py:39 basicConfig (seen in the host console). Needs a hunt test first.
- Wave 3 (abuse, ux, perf, cleanup): TX-15, TX-16, TX-17, TX-18, TX-19, ST-14, ST-16, ST-18, BT-10, BT-11, BT-12,
  BT-14, BT-15, BT-16, BT-17, BT-18, BT-19, BT-20, CM-11, CM-12, CM-13, CM-14, CM-15.

- MS-1 (task 32): accepted 2026-12-17; size made an .env value MAX_TRACKED_MESSAGES (orchestrator, task 33).

## Wave 2 (wrong-result)
Status 2026-12-18: all fixed and merged (tasks 34-36, baseline 9c3f130); check 1200 PASS + 19 xfail; seams PASS; scope 15 areas, all explained.
Decisions: decisions.md lines dated 2026-12-18 (W2-1 to W2-10). Base: see the log `note` "wave 2 base".

### 2A model reply parsing (task 34)
- BH-TX-7 language labels normalised to one code; unrecognised -> "unknown"; old stats rows merged once on load (W2-1).
- BH-TX-8 only an exact `SKIP` is the marker (W2-2).
- BH-TX-9 / BH-TX-10 an item with no matching entry fails; ids exactly 1..n are read as shifted by one (W2-3).

### 2B bot core, /translate, /ask (task 35)
- BH-BT-6 a newer edit replaces the one already queued; only the latest text is translated and posted.
- BH-BT-7 api_calls counts only requests that were sent, on every path (core.translate_message, the batch path,
  /translate text|message with a query, /translate range): the same cause in every caller.
- BH-BT-21 (task 32 note) an alert that can't be posted in a server's own log channel is written to the console log
  (W2-9); no fallback to another channel.
- BH-CM-6 range links from two channels: "❌ Both messages must be in the same channel." (W2-6).
- BH-CM-10 range translations are counted in /stats like /translate message.
- BH-CM-7 a failed /ask gives its daily call back and is not stored in the history (W2-7).
- BH-CM-9 a blank system_override falls back (W2-8).

### 2S small changes (task 36; orchestrator)
- BH-TX-13 message links anchored; `<…>` and `?query` accepted; bare text ending in digits is not an ID.
- BH-ST-13 context trimming counts the formatted (cut to 500) length.
- LOG-1 every log line printed twice: `bot.run(TOKEN, log_handler=None)`.
- BH-CM-18 (task 32 note) /config shows a bot-wide channel value as `(hidden)` except to the bot owner (W2-10).

## Not fixed in wave 2
- BH-TX-12: decided later with lingua and other detectors (W2-4).
- BH-BT-5: not fixed, Discord messages are at most 2000 characters (W2-5); its hunt test stays xfail as a record.

## Detection (task 38, after task 37)
- BH-TX-12 short English called foreign, BH-TX-14 Indonesian read as Tagalog: fixed by lingua (W3-D1).
- BH-TX-16 (merged duplicate: BH-TX-21, 2026-12-18 detector comparison): MIN_TEXT_LENGTH (8 characters) drops short Chinese/Japanese/Korean
  messages before detection, so they are never translated ("我们又输了"). Fix W3-D4.

## Wave 3 (2026-12-18; re-check: tasks/bugs/wave3-recheck.md, whose corrected fix ideas apply; decisions W3-1..W3-10)
### 3A bot core (task 41): BT-10, BT-11, BT-12 (W3-10), BT-16, BT-17, BT-18 (W3-7), BT-19, BT-20, W3-1 (posts never deleted)
### 3S stores and cleanup (task 42): ST-14, ST-16, ST-18 (W3-4, W3-5), CM-11, CM-14 (W3-8)
### 3C commands (task 43): CM-12, CM-13, CM-15, NEW-1 (W3-6)
### 3M small, orchestrator (task 44): TX-17 (W3-9), TX-18, TX-19
### Not fixed: TX-15 (W3-3, not a bug); BT-14, BT-15 (moot by W3-1); BT-5 (W2-5)

## Open, noted for later (user, 2026-12-25)
- Reaction silent when posting fails: if the translation embed can't be sent (for example no Embed Links, a Discord
  5xx, or an unwritable translations channel), the person who reacted is told nothing; only the log channel is
  alerted. Where: `bot/core.py` `_deliver` (`posted = … _send_public(…)`); only skipped and failed results answer
  through `_reply_to_reacted`. Possible fix: a short plain-text reply to the reacted message when `requested_by` is
  set and the post failed. Rare; the user will look later. Found by review of e8e0f97..5d434ed (not rerun since).
