# HANDOFF (orchestrator state; overwritten, not appended)
**Where:** branch `restructure`; baseline 48314af (task 38); tasks 39 (cleanup) and 40 (descriptions) merged after it (scope vs baseline shows task 40's /config areas only).
**In flight:** none; worktrees removed.
**Open:** CL-DC-4 (remove the .env migration) held back until the new code has run on the host and data/guild_config.json has "migrated_env": true. OUTPUT_MODE / TRANSLATIONS_CHANNEL_ID still read from .env into cfg though unused (settings tidy). Baseline move to the current head not yet asked.
**Next:** task 41 re-check -> merge wave 3 (41, 42, 43; 44 on branch) -> checks, module map, baseline (ask) -> task 45 /apikey reset (orchestrator) -> commit -> spawn a haiku agent to write a project changelog from the start (user request).
**Read first:** tasks/bugs/INDEX.md, tasks/bugs/wave3-recheck.md, decisions.md 2026-12-18 lines, ~/.claude/skills/wave/SKILL.md.
**Notes:** never start the bot; never bare git stash; the user's project is personal-use (no handover docs).
