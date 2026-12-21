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

## Word check after lingua (2026-12-21, task 46)
Lines: real tweets (cardiffnlp/tweet_sentiment_multilingual) cut to 2-7 words, English plus French, German, Italian,
Portuguese and Spanish, and the chat lines of corpus.py plus 110 English ones with typos, slang, names and short phrases.
"Wrong" = English called foreign, "missed" = foreign not caught.

| rule | tweets: wrong | missed | chat: wrong | missed |
| DETECTION_TARGET_CONFIDENCE 0.05 (old default) | 53/951 | 87/1186 | 33/160 | 4/149 |
| DETECTION_TARGET_CONFIDENCE 0.025 (the owner's value) | 12/951 | 271/1186 | 12/160 | 18/149 |
| word check, margin 0 | 6/951 | 73/1186 | 6/160 | 5/149 |

- lingua ignores word order (4134 of 4134 lines score the same shuffled). Removing words and looking for a changed
  verdict finds shaky lines, but short foreign lines are shaky too: no better than the word check, alone or combined.
- lingua's own memory is about 6 MB; its models are file-backed cache (about 210 MB). With less than that available a
  detection takes 0.3-2.5 s instead of 1-2 ms (it rereads them from disk), and detection runs on the event loop.
