# Wave brief (read fully before starting)

You fix one group of approved findings. Your task entry in `plan.md` names the group, its files, the regression tests and what you share with other groups. Your agent rules still apply. This brief adds what is different in a fix wave. The "behaviour-preserving" rule of the split, cleanup and hunts is lifted only for the findings in your group, and only as far as their decisions go.

## Read first
1. Your task entry in `plan.md`.
2. `tasks/bugs/INDEX.md`: your group's section.
3. `decisions.md`: a decision there overrides a finding's Expected line.
4. Each finding's full entry in `tasks/findings/<AREA>.md` (Where / Cause / Repro / Expected) and its repro test.

## Fixing
- Fix each finding at its cause, as its decision says, and in every other place inside your files where the same cause shows up. A fix that needs a file outside your Owns is a question.
- **Repro tests are the hunt tests.** Each confirmed finding has an `@finding("BH-…")` xfail test in `tests/hunt/<AREA>/`. When your fix makes it pass, remove its `@finding(...)` decorator in place: the test stays where it is and now pins the fixed behaviour (strict xfail turns a passing test into a failure, so `check` forces this). If a decision changes what the test should assert (an interface or a wording), change the test minimally and list it in your report.
- **Shared hunt files.** Several groups have tests in the same hunt file (`tests/hunt/ST/test_hunt_st.py`, `tests/hunt/CM/test_hunt_ask_admin.py`, …) and edit them in parallel. In a hunt file you touch only the tests of your own findings, never another test, a helper or the imports another test uses. The orchestrator merges these edits.
- A finding with no hunt test, and any new behaviour, gets a test in `tests/regress/test_<area>_<n>_<short_name>.py` (e.g. `tests/regress/test_bt_2_excluded_channel.py`) that fails before the fix and passes after.
- Keep each regression test minimal and scoped to its finding: the fewest steps that show the defect, and one or two assertions on the exact wrong value or behaviour. No broad journeys, and no re-testing of other features. Tests stay offline (`make_bot`, `data_dir`, the fakes), as CLAUDE.md says.
- A pin test (`tests/pin/**`, `tests/ask/**`, `tests/menu/**`) that asserts the old, wrong behaviour of one of your findings is updated in the same change and listed in your report. Pin files outside your Owns are a question.
- **What may change:** behaviour and user-visible text only as your findings' decisions say; log text where the fix needs it. **Only added, never renamed or removed:** settings keys, store shapes, command names and options, public names in `tests/seams/module_map.json`. A new top-level name goes in your report (the orchestrator adds it to the module map). A contract snapshot change (command, prompt, store) needs its row in `tasks/approved-changes/task-N.tsv`, citing a whole `decisions.md` line (CLAUDE.md).
- `config.py` belongs to task 18 in the first step of wave 1. A constant you need from it that is not there yet is a question.

## Ask before being creative
Decide ordinary fix details yourself. Stop and ask about a finding when its fix would:
- go beyond its decision or the finding's Expected line: a new feature, UI or setting, or a different approach you think is better;
- touch a file outside your Owns;
- need a frozen item changed (your agent rules say how to ask);
- or when the finding turns out not to be a bug, or its entry is wrong.

Leave that finding unfixed and carry on with the rest while you wait.

## Report
Your usual report, with this at the top, per finding: fixed / question / not a bug, the cause in one line, the files and functions changed, and the test that proves it. Then: every test you changed and why, every addition (names, store keys, reply texts), and the `check` and `check-scope --label task-N` results.
