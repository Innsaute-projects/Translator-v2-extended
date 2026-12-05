# Task 8 progress (cleanup BT: bot/*, api/client.py)
## Plan
1. Pins + probes (done). 2. Behaviour-preserving cleanup (done). 3. Proposals (done). 4. Checks, report (done).
5. After the user's answer: apply approved CL-BT ids, one commit each with a test (+ approval row if a snapshot changes).
## Done
- de75739 pins, 6abdf92 helpers, 7425490 folding, 321fe0d docstrings; proposals CL-BT-1..9; report written.
## Next
- Wait for the orchestrator's relay of the user's decision on CL-BT-1..9.
## Open questions
- CL-BT-1..9 (tasks/proposals/cleanup-BT.md), logged as `question`.
## Last check
- check.sh PASS (130 passed, 1 skipped); check-seams PASS; check-scope task-8 UNCHANGED.
