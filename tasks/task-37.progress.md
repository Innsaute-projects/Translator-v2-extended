# Task 37 progress
## Plan
1. config.language_name helper; prompts texts + render_prompt(max_context)  [done]
2. context.py: author_name, ContextMessage, channel_label, reply_quote, gather_context = N before  [done]
3. parsing.py: TranslationItem(text, author, reply_to, context, message_id, channel_id, channel, server), size = JSON alone + 40; batch_payload/single_payload; fit_to_budget removed  [done]
4. client.py: translate_batch/single(item) + max_context; over-budget warning in _complete_translation  [done]
5. core.py message_item/translation_item; translate.py range transcript (_range_items), typed text item  [done]
6. collect.py (4 cases incl. batch-en-nocontext), module_map (fit_to_budget removed)  [done, orchestrator OK]
7. fakes: Request.transcripts / .items; echo_translator handles new shapes  [done]
8. update failing tests  [done: all groups PASS]
9. regress tests tests/regress/test_p_*.py; tsv rows; report with rendered requests
## Orchestrator answers
single N=0: 'It comes without earlier messages (a server setting).'; batch N=0: no gap markers + 'Messages with an "id" come without earlier messages (a server setting), so other messages of the channel may lie between them.'


9. regress tests, tsv, requests file, report  [done]
## Last check
check PASS (1213 passed, 19 xfailed); check-seams PASS; check-scope 17 areas, all in Owns
## Verify round 1 [done]
1 language_name only for exact codes; 2 duplicate items get own id rows; 3 D3 comment. check PASS (1215), seams PASS, scope 17
## P7/P8 amendment [done]
ignored context flag; counted gap lines; decisions P7/P8 lines appended (main OK). check PASS 1223, seams PASS, scope 17
## Verify round 2 concern 5 [done]
gap counts from earlier_ids taken by the one-page context fetch (min(100, N+50)); no Discord call at send time. check PASS 1225
