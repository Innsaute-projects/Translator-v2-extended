# Task 15 progress (menu regroup and /notme removal)
## Plan
1. Code: /translate group (message|text|range+language), /autotranslate group (server|channel|mute|unmute|list), /glossary group, delete NotMeStore + bot.notme + opt-out check.
2. Tests: update owned pin/flow tests and probes to the new names; new tests/menu/ for each subcommand + notme cases.
3. Approvals tsv, collect.py store list, probes_core NotMeStore lines.
4. check.sh, check-scope --base 5a51a4d, commit, report.
## Done
- code: translate.py, moderation.py (+_field_value, _on_off), glossary.py, stores/guild.py (NotMeStore gone, AutoTranslateStore.settings), bot/core.py
- collect.py, probes_core.py, tasks/approved-changes/task-15.tsv (snapshots PASS)
- tests updated (pin CM/ST/BT, flow, probes_pin_cm) and tests/menu/test_menu.py written; all PASS
## Next
- review fix 1 (probe KeyError) committed; fix 2 (blank-value replies) HELD until the user confirms
## Open questions / assumptions
- blank `message`/`text` keeps the old "Provide either ... not both" reply (unchanged text rule)
- tests/diff/probes_pin_st.py (task 7's) still probes NotMeStore -> RAISES in scope; orchestrator to drop at merge
## Last check
- check.sh PASS (705); check-scope 16 areas, all owned
