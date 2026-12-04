# Task 8 progress (cleanup BT: bot/*, api/client.py)
## Plan
1. Pin tests tests/pin/BT/ (client, core, embeds, batching) + probes tests/diff/probes_pin_bt.py; commit "pins".
2. Behaviour-preserving cleanup, one kind per commit: (a) flatten/extract helpers (acquire, _request, chat history,
   _forget_messages, reaction, _flush, _post_translations, _deliver), (b) fold repeated followup loops, (c) docstrings/comments.
3. Proposals in tasks/proposals/cleanup-BT.md (no unused code: find-unused on the whole package shows none in BT).
4. check, check-scope (UNCHANGED), report; log question with CL ids.
## Done
- read code; find-unused: nothing in BT (all candidates have callers in commands/).
## Next
- step 1
## Open questions
## Last check
