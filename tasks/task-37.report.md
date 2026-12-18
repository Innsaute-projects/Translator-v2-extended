# Task 37 report: prompt redesign, chat transcripts (P1, P3, P4, P5, P6)
Approach: an item now carries its author, reply quote, context messages (ids, names, texts), channel and server;
`batch_payload` merges a pack into per-channel transcripts (each message once, time order, gap markers from what the
items' contexts prove adjacent), ids in transcript order mapped back to items. Prompt texts are the plan's, verbatim.
Rendered batch and single requests (system + user): tasks/task-37.requests.md (user batch, abridged: `{"server": "Alpha",
"channels": [{"name": "translate-on", "transcript": [{"author": "Ana/ana.k", ...}, {"id": 0, "author": "carlitos99", ...},
{"skipped": true}, ..., {"id": 1, "author": "Half_Redacted/innsaute", "text": "c'est ouf...", "reply_to": "Ben/benji: yeah it was insane"}]}]}`).
Built:
- config.language_name ("English (en)", "Simplified Chinese (zh-cn)"; unknown labels as typed); prompts: new texts,
  `{context_limit}` filled by render_prompt(..., max_context) (N=0 wordings as main specified).
- context: author_name, ContextMessage, channel_label ("parent › thread"), reply_quote (known messages first, else
  fetch), gather_context = the N messages before (no reply chain, no trim). /ask history lines use the new names.
- parsing: TranslationItem fields, size = its standalone JSON + ITEM_OVERHEAD_CHARS, batch_payload/single_payload;
  fit_to_budget removed. client: translate_batch/single(item, ..., max_context); over-budget requests are sent whole
  with a warning (batch and single). core: translation_item/message_item; _take_packed unchanged logic (P6 doc).
- /translate: typed text alone (no author/context); range = N before the range start + range messages, uncached marked.
Checks: `check` PASS (1213 passed, 19 xfailed); check-seams PASS; snapshots pass with tasks/approved-changes/task-37.tsv
(BATCH_PROMPT, SINGLE_PROMPT, render_prompt; P1/P3/P4/P5 lines). New tests/regress/test_p_prompt_transcripts.py (13).
Tests updated (decision P5/P6/P1 unless noted): payload readers in pin BT/CM, flow, menu, multi, regress bt_7/bt_9 use
the fake model's new `Request.items`/`.transcripts`; "into en" asserts become "into English (en)" (P1); pin ST
gather_context reply-chain/trim pins replaced by never-trim and reply_quote pins (P5, P6); fit_to_budget pins removed
and TranslationItem.size re-pinned (84 + 40, hand-computed); hunt BH-TX-11 now checks the item fits uncut (P6).
Orchestrator-approved edits outside the code Owns: tests/snapshots/collect.py (max_context=5, new "batch-en-nocontext"),
tests/seams/module_map.json (fit_to_budget removed). Diff probes + sigcompat call both signatures.
Scope (check-scope, 17 areas, all in Owns): translate_batch/single, _take_packed, on_message, on_raw_reaction_add,
register/model, _range_fits_budget, batch_budget/budgets/parsing[tx] (new request shape, longer prompt, P1/P5);
fit_to_budget, TranslationItem.size (P6/P5); render_prompt (P1/P4/P5); format_context/_context_text/_trim_oldest
(names "Ann/ann" in /ask lines, P3).
Assumptions: transcript texts keep newlines; context texts as before ("…", embed text, 500 chars); typed text sends the
command's server/channel names; with N=0 no gap markers; the range transcript leaves IGNORED_USER_IDS messages out
(tests/multi/test_range.py pins that their text is never sent; reverses my first assumption).
Open: tests/fakes/README.md doesn't yet mention Request.items/transcripts (not in my Owns).
