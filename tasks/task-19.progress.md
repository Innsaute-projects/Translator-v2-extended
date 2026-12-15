# Task 19 progress (1/B stores)
Plan:
- base.py: utf-8-sig read (ST-3); `_skip_if_bad` per-entry guard + `_checked` type check; `.bad` copy at load when anything dropped (ST-2, W2);
  save(): mkdir data dir (ST-1), owner-only 0600 via opener (ST-10, W8), `unsaved` flag (ST-7).
- guild.py / usage.py / keys.py: per-entry load with type checks (ST-4, ST-5, ST-6); authorize/revoke log only after a good save; ApiKey api_key repr=False (ST-17).
- Un-mark hunt tests (ST-7 adapted to `store.unsaved`); update pin tests asserting old behaviour; regress tests for extra cases.
Done: read; implemented base, guild, usage, keys; hunt tests un-marked (ST-7 adapted); pin test_pin_keys updated; tests/regress/test_st_{2,5,6,7,10}_*.py added.
Next: report written; wait for review.
Open questions: none.
Last check: full check PASS (831 passed), seams PASS, scope 1 area (ApiKey.__repr__)
