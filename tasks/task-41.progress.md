# Task 41 progress
Plan (core.py / client.py):
- W3-1: drop _posts/_delete_posts/_post_publicly; deletes still drop waiting requests. Pins updated; BT-14 hunt test rewritten to pin "post stays"; BT-15 has no test. probes_pin_bt.py "posts" line removed (main said (a)). tests/flow/test_flows.py reaction+delete test pins old behaviour (outside Owns; main's prompt: change tests a decision changes).
- BT-10: _flush/_translate_queued fail only what they still owe (owed list shrunk by _post_translations as it delivers; absorbed dups not failed).
- BT-11/12: _deliver remembers a public post in _reaction_translated (revision); reaction path remembers only skips.
- BT-16: on_raw_message_edit for uncached messages; _translated stores the translated text to compare.
- BT-17: _take_packed closes a group at its first non-fitting item.
- BT-18: close() tells everyone waiting (batches, preparing, queue, in flight) the restart text, cancels tasks, closes the API session, saves stats.
- BT-19: _deliver re-queue of non-forced runs _foreign_language; None -> dropped (requesters get a private forced one).
- BT-20: one lazy aiohttp session per client, closed by TranslationAPIClient.close().
Done: all fixes + tests; hunt markers removed; pins updated. Last: targeted PASS.
Next: none (built). Last check: PASS 1281, seams PASS, scope 3 areas.
Open: none.
