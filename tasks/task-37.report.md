# Task 37 report: prompt redesign, chat transcripts (P1, P3-P8)
Approach: an item carries its author, reply quote, context messages (ids, names, texts), channel and server;
`batch_payload` merges a pack into per-channel transcripts (each message once, time order; a counted gap line where the
contexts don't prove adjacency), ids in transcript order mapped back to items. Prompt texts are the plan's, verbatim.
Rendered batch and single requests (system + user, the user's example): tasks/task-37.requests.md.
Built: - config.language_name: "Name (code)" only for an exact code ("en", "PT", "zh-cn", "zh"→"Chinese (zh)"); else as typed; prompts: new texts,
  `{context_limit}` filled by render_prompt(..., max_context) (N=0 wordings as main specified).
- context: author_name, ContextMessage, channel_label ("parent › thread"), reply_quote (known messages first, else
  fetch), gather_context = the N messages before (no reply chain, no trim). /ask history lines use the new names.
- parsing: TranslationItem fields, size = its standalone JSON + ITEM_OVERHEAD_CHARS, batch_payload/single_payload;
  fit_to_budget removed. client: translate_batch/single(item, ..., max_context); over-budget requests are sent whole
  with a warning (batch and single). core: translation_item/message_item; _take_packed unchanged logic (P6 doc).
- /translate: typed text alone; range = N before + whole range, uncached marked. Probes: sigcompat.
- P7: ContextMessage.ignored -> {"ignored": true} on every path (range too); prompts' "ignored" line. P8: gap lines
  "... N more messages ..." counted by core.gap_counts -> context.count_between (new name GAP_COUNT_LIMIT = 100).
Checks: `check` PASS (1223 passed, 19 xfailed); check-seams PASS; snapshots pass with tasks/approved-changes/task-37.tsv
(BATCH/SINGLE_PROMPT, render_prompt; P1/P3/P4/P5/P7/P8; P7/P8 lines copied into decisions.md as main OK'd). Regress: 23.
Tests updated (P5/P6/P1): payload readers in pin BT/CM, flow, menu, multi, regress bt_7/bt_9 use the fake model's
new `Request.items`/`.transcripts`; "into en" asserts become "into English (en)" (P1); pin ST
gather_context reply-chain/trim pins replaced by never-trim and reply_quote pins (P5, P6); fit_to_budget pins removed
and TranslationItem.size re-pinned (84 + 40, hand-computed); hunt BH-TX-11 now checks the item fits uncut (P6).
Approved extra Owns: collect.py (max_context=5, case "batch-en-nocontext"), module_map.json (fit_to_budget removed).
Scope (17 areas, all Owns): translate_batch/single, _take_packed, on_message, on_raw_reaction_add, register/model,
_range_fits_budget, batch_budget/budgets/parsing[tx] (request shape, prompt length: P1/P5); fit_to_budget, Item.size
(P6/P5); render_prompt (P1/P4/P5); format_context/_context_text/_trim_oldest (names "Ann/ann" in /ask lines, P3).
Assumptions: transcript texts keep newlines; context texts as before ("…", embed text, 500 chars); typed text sends the
command's server/channel names; N=0: no gap lines; a failed count reads "... more messages ...", a 0 count no line.
Open: fakes README. Verify round 1: (1) typed labels ("pt-BR", "cantonese") reach the prompt as typed; the "spanish" pins restored;
(2) the same message twice in one pack gets an "id" row per item (copies count as one message for gaps); (3) D3
wording (superseded by P7). Then "zh" -> "Chinese (zh)"; then P7/P8 (tests updated: pin BT client, pin TX prompt,
multi/test_range.py: the ignored message is now context with "ignored": true).
