# Task 11 report: bug hunt ST (stores/*, cache.py, context.py, api/keys.py)

Approach: read every function in scope (base 7d31947, so including the per-user /ask prompts), followed the callers in
bot/core.py and commands/* to see what each store promise means in use, then confirmed each suspicion offline with
the fakes. No file under `translatebot/` was touched.

Built:
- `tasks/findings/ST.md`: 18 findings (17 confirmed with an xfail-strict test, 1 `likely`), most severe first, plus
  "Seen in other areas" (5 lines) and Fake gaps.
- `tests/hunt/ST/test_hunt_st.py`: 16 passing tests (pinned correct behaviour: atomic save, mute expiry, per-guild
  isolation, auto-translate order, cache staleness, per-user /ask prompts, quota reset) and 19 xfail tests (17 markers;
  BH-ST-6 runs on three stores).
- `tests/diff/probes_hunt_st.py`: 6 pure probes (keys `[hunt-st]`) that record the buggy behaviour for later fixes.

Findings in brief: data-loss BH-ST-1 (no `data/` dir is ever created, so a fresh install saves nothing), 2 (CL-ST-1),
3 (UTF-8 BOM = corrupt), 4 (CL-ST-2), 6 (any one bad guild entry empties a store), 7 (failed saves are invisible);
security BH-ST-8 (/ask `channel_history` skips the asker's Read Message History check), 10 (api_keys.json is 0644),
17 (ApiKey repr shows the secret); crash 5, 9; abuse 11 (one global /ask quota), 12 (unbounded glossary); 13 trimming
counts text that format_context cuts; 14-16 cache flush, global revision, unmute of an expired mute; 18 cleanup.
CL-ST-3 (rejected) and CL-ST-4/5 (applied) need nothing further; CL-ST-1/2 are BH-ST-2/4.

Checks: `scripts/check.sh tests/hunt/ST` PASS (16 passed, 19 xfailed); full `scripts/check.sh` PASS (744 passed,
1 skipped, 19 xfailed); pyflakes clean on the new files; `scripts/check-scope.sh --label task-11 --base 7d31947` ->
UNCHANGED (no package code changed). Every confirmed finding has a marked test and every marker an entry (checked
by comparing the marker list with the entry list). No old tests changed; no approved-changes file needed.

Assumptions: the expected behaviours of BH-ST-11 (quota per user) and BH-ST-12 (a glossary cap) are design choices;
the tests state them as "some bound/separation exists" and the fix needs the user's decision. BH-ST-8's fix may sit in
commands/ask.py (CM) or as a permission argument to `gather_channel_history`.

Open issues for other tasks: see "Seen in other areas" in ST.md: `_channel_history_note` single-pass replace (fence
escape), /ask quota not refunded on failure, `ask_history` never pruned, `_sort_batch` fetches history per pending
message, `_parse_duration` has no cap (the cause of BH-ST-9). The BH-ST-1 fix (create DATA_DIR) touches
`stores/base.py` or `config.py`.
