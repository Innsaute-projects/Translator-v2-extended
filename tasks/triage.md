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
