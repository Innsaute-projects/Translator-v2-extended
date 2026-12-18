# Detector comparison (2026-12-18, orchestrator; scratch venv, no bot code imported)
Corpus: corpus.py, written for the test: 60 English chat lines, 150 short lines in 16 languages (incl. id, tl, Taglish).
Pre-filters as text.py (min length 8, letters, shorthand). RSS = peak process memory after the whole corpus.

| detector / rule | English called foreign | foreign caught (of 135 checked) | RSS |
| langdetect, p >= 0.6 (today) | 11 / 60 | 127 | 75 MB |
| lingua, all 75 languages, top != en | 7 / 60 | 135 | 140 MB |
| lingua, all, top != en AND P(en) < 0.05, shorthand words removed first | 0 / 60 | 131 | 140 MB |
| lingua, 17 languages only, top != en | 0 / 60 | 135 | 51 MB |

Per language (lingua, all minus one): 0-3 MB each (English, Spanish 3; Tagalog 1; Chinese, Japanese 0: script-detected).
Disk: lingua's wheel is one 292 MB library (all models built in), whatever the language list.
Found: MIN_TEXT_LENGTH (8 characters) filters out 14 of 15 short Chinese/Japanese/Korean lines before detection; at 3 all are caught.

Correction (2026-12-18, task 38): the RSS figures above were measured with lingua installed under /tmp (scratch venv) and
undercount. The same script with lingua installed in the project's .venv gives 232 MB for all 75 languages (vs 140), so
lingua costs about +157 MB over langdetect, not +65 MB. In the bot's test process: 71 MB before the first detection,
289 MB after the whole corpus. Low-accuracy mode: 230 MB and worse English results.
