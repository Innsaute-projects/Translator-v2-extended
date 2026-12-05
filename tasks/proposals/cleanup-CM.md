# Cleanup proposals: CM (commands/*, app.py), task 9

Unused code: `scripts/find-unused.sh translatebot/commands translatebot/app.py` reports only
`translatebot/app.py:10: unused function 'main'`, which `main.py` imports and calls (`git grep -n "import main" main.py`).
Nothing in CM is unused, so there is no `delete-unused` entry.

## CL-CM-1: /ask channel_history shares history the invoker may not be allowed to read
Kind:       suspected-bug
Where:      translatebot/commands/ask.py:ask_command
Evidence:   `gather_channel_history(interaction.channel, channel_history)` reads with the bot's permissions; there is no
            `_readable_channel` / `read_message_history` check for the invoking user (contrast /translate and
            /translaterange, which go through `helpers._readable_channel`). With `public=True` the model's summary of that
            history is posted to the channel. Only the owner and owner-allowed users can run /ask, which limits the reach.
Change:     none in cleanup (suspected-bug: for the CM bug hunt). A fix would read history only when
            `_can_read(interaction.permissions)` holds, else answer an ephemeral ❌.
Risk:       allowed users who rely on reading history in channels where they lack Read Message History lose it.
Status:     to the CM bug hunt, no change in cleanup (2026-12-05  CL-TX-7 deferred to the bug-fix waves; CL-ST-3 optional tidy rejected (no code change); all suspected-bug CLs go to the batch-3 hunts (user, per recommendation))

## CL-CM-2: /translaterange ignores the channel of `to_message`
Kind:       suspected-bug
Where:      translatebot/commands/translate.py:translate_range
Evidence:   only `start[0]` (the channel of `from_message`) is resolved; `end[0]` is never compared. Two links from
            different channels give a range of IDs fetched from the first channel (usually "No messages found" or an
            unexpected slice), with no message saying the links disagree.
Change:     none in cleanup (for the CM bug hunt). A fix would answer "❌ Both messages must be in the same channel."
            when both links carry different channel ids.
Risk:       none beyond the new refusal.
Status:     to the CM bug hunt, no change in cleanup (2026-12-05  CL-TX-7 deferred to the bug-fix waves; CL-ST-3 optional tidy rejected (no code change); all suspected-bug CLs go to the batch-3 hunts (user, per recommendation))

## CL-CM-3: /translaterange cooldown can tell the user to wait "0s"
Kind:       suspected-bug
Where:      translatebot/commands/translate.py:translaterange_command
Evidence:   `remaining = int(RANGE_TRANSLATE_COOLDOWN - (now - last_used))` truncates; in the last second of the
            cooldown the reply is "⏱️ Please wait 0s before using this command again."
Change:     none in cleanup (ux, for the bug hunt). A fix would use `math.ceil`.
Risk:       reply text changes by one second.
Status:     to the CM bug hunt, no change in cleanup (2026-12-05  CL-TX-7 deferred to the bug-fix waves; CL-ST-3 optional tidy rejected (no code change); all suspected-bug CLs go to the batch-3 hunts (user, per recommendation))

## CL-CM-4: /notmelist cuts a list at 1000 characters, possibly mid-mention
Kind:       suspected-bug
Where:      translatebot/commands/moderation.py:notmelist_command (inner user_list)
Evidence:   `listing[:1000] + f"\n…and {len(entries)} total"` slices the joined text, so the last line can be half a
            `<@id>` mention; "…and N total" gives the total, not the number left out. Members missing from the member
            cache are shown as "(left server)" even if they are still in the server.
Change:     none in cleanup (ux, for the bug hunt). A fix would cut at a line boundary and say "…and N more".
Risk:       embed text changes.
Status:     to the CM bug hunt, no change in cleanup (2026-12-05  CL-TX-7 deferred to the bug-fix waves; CL-ST-3 optional tidy rejected (no code change); all suspected-bug CLs go to the batch-3 hunts (user, per recommendation))

## CL-CM-5: private-thread links crash for users without Manage Threads (Thread has no get_member)
Kind:       suspected-bug
Where:      translatebot/commands/helpers.py:_readable_channel
Evidence:   `channel.get_member(user.id)` on a private thread; discord.py 2.7.1 `discord.Thread` has no `get_member`
            (`grep -n "def get_member" .venv/lib/python3*/site-packages/discord/threads.py` finds nothing; only
            `fetch_member`). The AttributeError escapes, so /translate, /translateto and /translaterange with a
            private-thread link answer the generic "Something went wrong" for every member and non-member alike.
            Pinned: tests/pin/CM/test_helpers.py::test_readable_channel_private_thread_fails_for_a_*_with_attribute_error.
            Same as the kickoff split note on the private-thread get_member crash.
Change:     none in cleanup (crash, for the CM bug hunt). A fix would check membership with
            `await channel.fetch_member(user.id)` alone (or `discord.utils.get(channel.members, id=user.id)` first).
Risk:       members of private threads could then read them through the bot, as intended.
Status:     to the CM bug hunt, no change in cleanup (2026-12-05  CL-TX-7 deferred to the bug-fix waves; CL-ST-3 optional tidy rejected (no code change); all suspected-bug CLs go to the batch-3 hunts (user, per recommendation))
