# Triage after batch 3 (orchestrator; for the user's decisions before /wave)
Findings: tasks/findings/{TX,ST,BT,CM}.md (75 total: 8 crash, 6 data-loss, 10 security, 19 wrong-result, 6 abuse,
19 ux, 4 perf, 3 cleanup). 17 are `Multi-server: yes` and map onto tasks/proposals/multi-server.md leaks L1–L8.

## Proposed order (recommendation)
1. Wave 1, safety: every finding with Severity crash, data-loss or security and `Multi-server: no` (e.g. TX-1 token
   leak via ${VAR}, ST-1 data/ never created, ST-2/4/6 one bad entry wipes a store, CM-2/3 /ask history, BT-1 /ask error text).
2. Multi-server build (task 14 design, M1→M2a–c→M3): absorbs the 17 multi-server findings (CM-1, BT-3/4/8, ST-15, …).
3. Wave 2, wrong results; wave 3, ux/abuse/perf, incl. the lingua detector switch (D8).

## Decisions needed (recommendation in brackets)
D1  /ask daily quota (ST-11): per user or per server? [per user, same daily number]
D2  Glossary cap (ST-12, CM-5): [100 terms per server, 50 chars each; /glossary list paginates]
D3  IGNORED_USER_IDS means never translate, reactions included (BT-13)? [yes]
D4  Per-user limits on reaction/edit translations (BT-9) and /translate text|message (CM-17)? [one cooldown: 5 s per user]
D5  Slash /translate follows WATCHED_CHANNEL_IDS like the menu (CM-16)? [moot if Q3=A; else yes]
D6  Indonesian→Tagalog (TX-14): won't fix in langdetect [yes; solved by D8 if approved]
D7  Multi-server Q1–Q12 (tasks/proposals/multi-server.md §6) [all as recommended there; Q3 needs a fact: is
    WATCHED_CHANNEL_IDS set in the live .env?]
D8  Switch language detection to lingua, restricted to the servers' languages (needs the language list) [yes]

## Wave 1 detail (orchestrator, 2026-12-15; planning only, nothing started)
Correction to "Proposed order" item 1: wave 1 covers every crash, data-loss and security finding whose fix does not
depend on the multi-server design. That includes 4 marked `Multi-server: yes` whose cause is not per-server (TX-1,
TX-2, ST-6, ST-8). BT-3 goes to M2a (log routing) and CM-1 to M2b (/config per server).
22 findings, 21 distinct: CM-2 duplicates ST-8 and merges into ST-8 (the first ID).

Groups (one cause per group, disjoint files; task numbers from 18, since 17 was the CL-TX-2/BT-9 apply):
- 1A config loading: TX-1, TX-2, TX-5. Owns config.py.
- 1B stores: ST-1, ST-2, ST-3, ST-4, ST-5, ST-6, ST-10, ST-17, plus ST-7's store half (mutators report a failed save).
  Owns stores/{base,guild,usage}.py, api/keys.py.
- 1C API replies: TX-3, TX-6, BT-1. Owns api/{parsing,client}.py.
- 1D durations: TX-4, ST-9, CM-8 (one cause: text.py:_parse_duration). Owns text.py, commands/moderation.py.
- 1E /ask history: ST-8 (=CM-2), CM-3. Owns commands/ask.py.
- 1F private threads: CM-4. Owns commands/helpers.py.
- 1G, after 1A-F merge: excluding channels from the shared translations channel (W4, which replaces BT-2's
  fix; decisions.md 2026-12-15). Owns bot/core.py, stores/guild.py, commands/moderation.py.
- 1H, after 1G: ST-7's command half (every mutating command says when a save failed).
  Owns commands/{admin,apikey,glossary,moderation,ask}.py.

Choices for the user (recommendation first; silence keeps it):
W1  Mute duration (TX-4, ST-9, CM-8; the only caller is /autotranslate mute): accept more than 0 and at most 365d,
    else "❌ Duration must be between 1s and 365d. Leave it empty to mute indefinitely." [alt: clamp to 365d]
W2  Bad data files (ST-2, ST-4, ST-5, ST-6), one rule for every store: skip and log each bad entry; when anything
    was dropped (whole file or one entry), first copy the file to `<name>.<YYYYmmdd-HHMMSS>.bad` so no save erases it.
W3  Failed save (ST-7): the reply keeps its success text plus "-# ⚠️ Couldn't save to disk: this lasts until the
    bot restarts." [alt: reply ❌ and undo the change in memory]
W4  REPLACED by the user: no permission check; mods exclude channels from the shared translations channel (1G).
    Settled 2026-12-15: posts stay in the excluded channel; `/autotranslate exclude`; threads follow the parent.
W5  /ask failure text (BT-1): "⚠️ Request failed. The details are in the bot's log."
W6  /ask channel_history without Read Message History (ST-8): ephemeral "❌ You need Read Message History in this
    channel to use `channel_history`." [alt: answer without history, with a note]
W7  .env loaded literally (TX-1): `${...}` is no longer expanded. Fact needed: does the live .env use `${` on purpose?
W8  File mode (ST-10): every data file written owner-only (0600), not only api_keys.json.
No choice: TX-2 ("must be a finite number"), TX-3 (cap at MAX_RATE_LIMIT_COOLDOWN), TX-5 (startup stops with a line
naming the variable, as config problems already do at app.py:16), TX-6, ST-1, ST-3, ST-17, CM-3, CM-4.

Before wave 1: an explicit yes to move `baseline` bc952a8 -> 38229f5 (old tag kept as `baseline-v2`). Since bc952a8
the only changed areas are the 22 menu-rework areas of tasks 15-16 (tasks/scope/batch-2b.txt, decisions.md 23-32);
production code is identical between 7d31947 and 38229f5.

## Status after wave 1 (2026-12-15)
- Wave 1 done: all 22 findings fixed (tasks/bugs/INDEX.md), merged, `baseline` moved to 451d9c6 (decisions.md).
- 2026-12-17: D1-D7 and Q1-Q12 answered (decisions.md). Was: D1-D7 above and Q1-Q12 (tasks/proposals/multi-server.md section 6).
  - Q3 fact known: WATCHED_CHANNEL_IDS is set in the live .env and the user will change it later (decisions.md).
  - D8 (lingua) needs the list of languages the servers use; it lands in wave 3, so it can wait.
  - The multi-server design predates wave 1. Before contract v2, re-read section 3.6 against task 24: the dedicated channel
    now has a per-guild exclusion list, private threads and unknown channels stay in place, and `_output_channel` takes
    `excluded`. M2a builds on that. BH-BT-4 (missing dedicated channel silences every server) is still open there.
- After the build: wave 2 (wrong-result) and wave 3 (ux, abuse, perf, cleanup), lists in tasks/bugs/INDEX.md "Not fixed in wave 1".
