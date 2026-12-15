# Task 25: 1/H failed-save notices

## Findings
- BH-ST-7 command half: **fixed**. Cause: commands dropped the store's save result, so a lost change looked saved.
  Files: `commands/helpers.py` (`_save_note(*stores)`, `_SAVE_NOTE`), used in `admin.py` (/password), `apikey.py`
  (add, remove), `glossary.py` (add, remove), `moderation.py` (server, channel, exclude, mute, unmute),
  `ask.py` (/asksystem set and reset, /askallow, /askaccess set). Proof: `tests/regress/test_st_7_save_notice.py`.

## Approach
One helper returns "\n-# ⚠️ Couldn't save to disk: this lasts until the bot restarts." when any given store has
`unsaved` True, else "". It is appended to success replies that report a change, as the last line. No-op replies
("already in the glossary", "wasn't muted", views) get no note. Store code and the success text are untouched.

## Tests
- New: `tests/regress/test_st_7_save_notice.py` (os.replace patched to fail): one test per family (activation, keys,
  glossary, auto-translate settings and mutes, /ask settings) plus one for "no note when saved or nothing changed".
- No existing test changed. No approved-changes row (no command, prompt or store shape changed).

## Checks
- `check`: PASS (943 passed, 1 skipped, 48 xfailed).
- `check-scope --label task-25 --base HEAD`: UNCHANGED (the probes only run successful saves). Against `baseline`
  it lists the earlier waves' areas only.

## Assumptions / notes
- /config persists to .env, not a store: no note. /ask quota counting, stats and expiry cleanup untouched (brief).
- New top-level name for the module map: `commands/helpers.py:_save_note`.

## Review round 1
- /askallow remove:true now adds the note whenever disallow() saved, including a user who is not allow-listed but had a permission or prompt (ask.py, the remove path appends `_save_note(config)` after `disallow()` whatever it returned). Test added; check PASS (944 passed).
