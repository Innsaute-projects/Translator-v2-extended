# Notes from kickoff (orchestrator), for the cleanup and hunt tasks of the matching area
- TX translatebot/text.py:detect_foreign_language: Indonesian chat "wkwk iya bang nanti malam kita main bareng ya" is detected as `tl` (Tagalog); see tests/diff/probes_core.py corpus. The language label may matter for stats and notes.
- TX translatebot/config.py:_text: never referenced anywhere (vulture, confirmed by grep at kickoff). Candidate for removal (needs the user's approval).
- ST data/stats.json (the user's live copy) has a by_language key "English (heavily misspelled chat slang)": _result_from_entry cuts labels to MAX_LANGUAGE_LABEL (16), yet this 39-char label was stored: find the path that writes it (another code path, or data from an older version).
