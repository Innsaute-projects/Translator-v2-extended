# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`; baseline 99dbe44 (wave 3 + /apikey reset; old baseline-v9). check 1340 PASS + 1 xfail (BT-5), seams PASS.
**In flight:** verifier for task 45 (/apikey reset); haiku helper writing CHANGELOG.md at the repo root (user request).
**Open:** CL-DC-4 (remove the .env migration) held until the host has run the new code ("migrated_env": true). OUTPUT_MODE / TRANSLATIONS_CHANNEL_ID still read from .env into cfg though unused. Optional /apikey test and clearer key statuses (user picked only reset). BT-5, TX-15 not fixed by decision.
**Next:** read task 45's verify; read CHANGELOG.md, fix factual slips, commit it; report to the user.
**Read first:** decisions.md (2026-12-18 lines), tasks/bugs/INDEX.md, tasks/bugs/wave3-recheck.md.
**Notes:** never start the bot; never bare git stash; personal-use project; baseline moves need no asking (standing OK).
