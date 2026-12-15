# Task 20 report: 1/C API replies

All three findings fixed. `check` PASS, `check-scope --label task-20`: 4 areas, all inside Owns (client `_record_failure`, `chat`; parsing `_retry_after`).

## Per finding
- BH-TX-3 fixed. Cause: Retry-After not bounded, and the client capped only its own backoff. `parsing._retry_after` now clamps to 0..MAX_RATE_LIMIT_COOLDOWN (inf/huge = cap, nan = 0); new `TranslationAPIClient._server_wait` applies the same clamp to `exc.retry_after` in `_record_failure` (covers hand-built APIErrors). Tests: the 3 hunt tests (un-marked), tests/regress/test_tx_3_retry_after_nan.py.
- BH-TX-6 fixed. Cause: only ValueError caught, and a raw_decode at every bracket (quadratic). `_extract_json` catches RecursionError (returns None) and stops once its failed tries have scanned more than `_MAX_SCAN_PASSES` (4) times the reply length (a cheap failing bracket costs almost nothing; 100 `[a]` notes before the JSON still parse). Tests: 2 hunt tests (un-marked), tests/regress/test_tx_6_unclosed_brackets.py (40000 unclosed "[" returns None in under 2 s; it took about 16 s before).
- BH-BT-1 fixed (decision W5). `chat` replies "⚠️ Request failed. The details are in the bot's log."; `_log_request_failure` already logs the exception. Tests: hunt test (un-marked), tests/regress/test_bt_1_ask_failure_text.py.

## Tests changed (decision: INDEX 1C TX-3 cap, W5)
- tests/pin/BT/test_client.py: `test_429_retry_after_wins_when_longer` now uses 300 s (not capped); new `test_429_retry_after_is_capped_at_the_maximum_cooldown` (900 -> 600, alert "10 min"); `test_chat_errors` expects the W5 text.
- tests/pin/TX/test_pin_prompts_parsing.py: `inf` Retry-After now 600.0, added "1e9" -> 600.0.

## Additions
- New private name `parsing._MAX_SCAN_PASSES = 4` and `TranslationAPIClient._server_wait`. Assumption: the constant lives in parsing.py because config.py is task 18's; move it to config.py if you want constants only there.
- parsing.py now imports `MAX_RATE_LIMIT_COOLDOWN` from config.
- No snapshot rows needed (snapshot tests pass); no store or command changes.

## Review amendment
Concern 1 fixed: `_MAX_JSON_STARTS` replaced by a scan budget (`_MAX_SCAN_PASSES = 4` times the reply length, summing `error.pos - start` per failed try). The chatter test now asserts `"Notes " + "[a] " * 100 + '{"id": 0}'` parses to `{"id": 0}`; the "first value wins" test is dropped. check PASS.
