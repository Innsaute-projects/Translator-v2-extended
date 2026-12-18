# Task 38 progress

Plan
1. requirements.txt: langdetect -> lingua-language-detector>=2.2.0 (done, installed via setup.sh).
2. config.py: drop langdetect seed/imports; TARGET_LANGUAGE_CODES (lingua codes + zh-cn/zh-tw + no, kn, ml, ne) replaces
   LANGDETECT_CODES; lingua language lookup; DETECTION_TARGET_CONFIDENCE replaces LANGDETECT_CONFIDENCE_THRESHOLD.
3. text.py: one lazy lingua detector (all languages, high accuracy); rule both-strip:high; W3-D4 CJK skip of min length;
   None top -> "unknown"; target kn/ml/ne -> always foreign; target no = nb+nn summed.
4. guild_config.py: drop stored LANGDETECT_CONFIDENCE_THRESHOLD with one info log, no .bad copy.
5. Tests: conftest setting list, pins, multi, diff probes, hunt TX-12/14 markers, regress tests (W3-D4, Q1-Q3, dropped key,
   /config), snapshot approval rows (command config payload), module_map (2 names).
6. RSS measure, check, check-seams, check-scope, report.

Answers from main (2026-12-18): Q1 no=nb+nn summed; Q2 keep kn/ml/ne, always foreign; Q3 letters + no language -> "unknown";
Q4 TARGET_LANGUAGE_CODES replaces LANGDETECT_CODES, I edit module_map for those two names.

Open: BH-TX-16 marker (same cause as TX-21) - asked main whether to remove it.

Done: step 1.
Next: step 2.

Update: steps 2-5 done (config, text, guild_config, .env.example, tests, approval row). check PASS (after tsv), seams PASS.
Next: check-scope, RSS measurement, full check, commit, report.
Done: all steps; check PASS, seams PASS, scope 7 areas explained; committed with report.
