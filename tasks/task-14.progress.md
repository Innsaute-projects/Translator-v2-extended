# Task 14 progress
Plan: read config/core/commands/stores; inventory globals with file:line; write tasks/proposals/multi-server.md
(inventory, contracts v2, task split, risks, questions); commit; report.
Done: proposal written and committed (18f6c00); report tasks/task-14.report.md committed; logged `built`; handback sent.
Stopped on coordinator request (usage limit).
Next (on resume): fold in the hosting limit the coordinator gave: 512 MB RAM and 1 GB disk.
  - §5 Risks + §1.2: one shared cache, CACHE_MAX_CHARS default 20,000,000 chars (config.py:50), can reach
    tens to 100+ MB of Python strings; with many servers, check the defaults against 512 MB and consider a
    lower default or a question to the user.
  - data/ growth (stats, guild_config, mutes per server) against 1 GB disk: small, but note it.
  - Possibly add a question to §6 (Q10) about the cache budget under 512 MB. Then append to the report and log `built`.
Open questions: Q1-Q9 in the proposal, for the user.
Last check: cites spot-checked; no code changed, check not needed.
