# Task 38 report: detection with lingua
Findings: BH-TX-12 fixed (short English no longer foreign; hunt test unmarked). BH-TX-14 fixed (Indonesian -> "id"; unmarked).
BH-TX-16 fixed by W3-D4; BH-TX-21 is a duplicate merged into it (main, 2026-12-18); BH-TX-16's markers removed in place.
Approach: one lingua detector (all 75 languages, high accuracy), built on first use and cached; rule "both-strip:high".
Built: requirements.txt: langdetect -> lingua-language-detector>=2.2.0 (setup.sh installed it).
- config.py: langdetect seed/imports gone; `TARGET_LANGUAGE_CODES` (lingua codes + zh-cn, zh-tw, no, kn, ml, ne) replaces
  LANGDETECT_CODES for the TARGET_LANGUAGE parser and language_name; new `lingua_languages(code)` and `_LINGUA_BY_CODE`;
  `DETECTION_TARGET_CONFIDENCE` ("0.05", 0-1, scope guild) replaces LANGDETECT_CONFIDENCE_THRESHOLD, with a comment.
- text.py `detect_foreign_language`: same pre-filters except W3-D4 (`_CJK_RE`: Han, kana, Hangul skip MIN_TEXT_LENGTH);
  shorthand words removed (`_without_shorthand`, kept if empty); foreign when top not in target and summed target
  confidence < setting; code via normalize_language. Main's answers: Q1 "no"/"nb"/"nn" = Bokmal+Nynorsk summed;
  Q2 kn/ml/ne stay valid targets and everything is foreign there; Q3 letters but no language -> "unknown";
  Q4 TARGET_LANGUAGE_CODES replaces LANGDETECT_CODES (module_map.json edited for those two names).
- stores/guild_config.py: stored LANGDETECT_CONFIDENCE_THRESHOLD dropped on load (`_RETIRED_SETTINGS`), one info line,
  no .bad copy; gone at the next save. A .env value of the old key is ignored (load_config reads SETTINGS only).
- .env.example: commented DETECTION_TARGET_CONFIDENCE line (main: (a), since /config has no per-setting descriptions).
New names (module map): config `lingua_languages`, `_LINGUA_BY_CODE`; text `_CJK_RE`, `_without_shorthand`, `_language_detector`; guild_config `_RETIRED_SETTINGS`.
Checks: `check` PASS (1245 passed, 16 xfailed); `check-seams` PASS; pyflakes clean.
RSS (test process, VmRSS): 71 MB before, 140 MB after one detection, 289 MB after the corpus (0.5 ms/line). measure.py
now gives 232 MB, not RESULTS.md's 140 MB, so the cost vs langdetect (75 MB) is about +157 MB, not +65 MB. Main confirmed
140 was a scratch-venv mismatch; kept as built. Corpus: English called foreign 0/60, foreign caught 145/150.
Tests changed: pin_text (wkwk -> "id"; DETECTION_TARGET_CONFIDENCE 0 replaces threshold 1.0; the LangDetectException test
is replaced by "one detector reused"); pin_config settings table; multi/test_isolation (old key 1.0 -> new key 0, both
mean "nothing foreign"); conftest setting list; diff probes set the new key too. New: tests/regress/test_tx_21_cjk_min_length.py,
test_w3_d1_lingua_detection.py (Q1-Q4, rule, shorthand strip), test_w3_d3_detection_setting.py (stored key, .env, /config).
Approval: tasks/approved-changes/task-38.tsv, command * config (key choices), citing W3-D3.
Scope (check-scope task-38, 7 areas), all explained by W3-D1..D4:
- text.py detect_foreign_language (+[pin], [tx]): lingua outputs; threshold semantics inverted (1 = most foreign, 0 = none).
- config.py SETTINGS/both keys, config_problems+display_setting[pin]: setting swap (default shown 0.05).
- commands:/config: key choices come from SETTINGS (W3-D3, approved row); no commands/ file was edited.
Open: CLAUDE.md "Runtime" still names langdetect; .venv keeps langdetect (baseline side of check-scope needs it).
## Verify round 1 (fixes 1, 2; 3 with the user, 4 accepted)
1. W3-D4 narrowed: MIN_TEXT_LENGTH is skipped only with 2+ Han, kana or Hangul syllables (`_CJK_MIN_CHARACTERS`); jamo,
   halfwidth kana and the "・"/"ー" marks don't count. Regress: "ㅋㅋㅋ", "ㅎㅎ", "草", "笑", "ｗｗｗ ｸｻ" -> None; "我们又输了" -> zh-cn.
2. `text.build_language_detector()` builds the detector with preloaded models once; `TranslateBot.setup_hook` runs it first,
   via `asyncio.to_thread`, before login. Until it exists detection skips (returns None; chosen as simplest; in production
   no gateway event precedes setup_hook). Tests: conftest and the diff side harness build it once (orchestrator files,
   one line each); tests/regress/test_w3_d1_detector_startup.py (build runs in a non-main thread; skip until built).
   Measured: lazy first call 9 ms worst case, preloaded build 3 ms + 1.4 ms worst call (lingua 2.2 maps models in lazily).
CLAUDE.md Runtime line now names lingua-language-detector. New name: text `build_language_detector`, `_DETECTOR`,
`_CJK_MIN_CHARACTERS` (`_language_detector` now returns Optional). check PASS (1252), seams PASS, scope same 7 areas.
