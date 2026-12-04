# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`, scaffold commit on top of `main` (= tag `baseline`, the original main.py). No batch running.
**In flight:** nothing. No agents, no parked jobs.
**Open:**
- plan.md awaits user approval (Contracts section first).
- Noted for the hunters (not filed yet): Indonesian chat "wkwk iya bang…" is detected as `tl` by langdetect (probes_core corpus).
**Next:** on approval, `/dispatch` batch 1 (tasks 1, 2, 3, 4 in parallel). Merge order 1→2→3→4, with check, check-seams, check-scope after each.
**Read first:** plan.md, decisions.md, tests/seams/module_map.json, CLAUDE.md.
**Notes:** state files were moved to data/ (git-ignored); .env stays at the root, live token, never start the bot.
