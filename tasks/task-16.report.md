# Task 16 report: per-user /ask system prompts

Approach (updated for decisions.md 31: the owner's prompt applies to the owner only): the store holds the new data and the precedence rule; `ask.py` only asks it. `AskConfigStore` gains
`user_system_prompts` and `system_user_ids` (old files load unchanged; `dump` always writes both keys), with
`can_set_system_prompt`, `effective_system_prompt` (owner: saved > default; others: own, while permitted > default), `set_user_system_prompt`,
`grant_system`, `revoke_system`; `disallow` now also drops the user's permission and prompt.

Built
- `translatebot/stores/usage.py` (AskConfigStore only), `translatebot/commands/ask.py`.
- `/asksystem`: no `default_permissions`, description "Set your own /ask system prompt (owner, or users allowed to).";
  owner path and texts unchanged (sets `system_prompt`); permitted users set/view/reset their own (new texts, the view
  names the source); everyone else gets one denial text pointing at `/askallow` with `system:true`.
- `/askallow user remove? system?`: system true = add + grant, false = revoke and delete the prompt (never adds; an unlisted user gets "isn't on the allow-list"),
  remove = drops user, permission, prompt. Without `system` the old texts are unchanged; system lines are appended.
- `/ask system_override`: refused (ephemeral ❌, before quota) unless owner or permitted user; the saved prompt used is
  `effective_system_prompt` of the caller.
- `/askaccess` view adds a "May set their own system prompt" line only when someone has the permission.
- Tests: `tests/ask/test_ask_user_prompts.py` (old file loads, each precedence step, grant/revoke/remove,
  non-permitted allowed user refused, access off blocks non-owners, override rules); `tests/diff/probes_ask.py`.
- `tasks/approved-changes/task-16.tsv`: command ask (dec. 28), asksystem, askallow, store ask_config.json (dec. 25).

Checks: full `scripts/check.sh` PASS (704 passed, 1 skipped). check-scope `--label task-16 --base 5a51a4d`: 6 areas,
all inside Owns: commands /ask, /askallow, /asksystem; AskConfigStore (+ its pin-st probe); my new probe area
`ask.py:register[ask]` (absent in the base).

Updated old tests: `tests/pin/CM/test_ask.py` (two saved-file dicts gain the two new keys; "asksystem refuses anyone but
the owner" becomes "refuses a user without the permission", dec. 25), `tests/pin/ST/test_pin_usage.py` (dump shape, dec. 25).

Assumptions
- `remove` wins over `system`.
- The permission only counts while the user is allowed and `/askaccess` is on (owner always); `system_override` follows the same rule.
- The owner's `/asksystem` view text is unchanged (no source line); non-owners see their prompt's source.
- `system_override` check uses truthiness, like the existing usage of the option.

Open: `commands/helpers.py` denial text (`_require_ask_access`) is unchanged and still says "add you with `/askallow`".

## Review fixes (verify CONCERNS 4)
1. `/askallow system:false` only revokes; unlisted user: nothing changes, "{mention} isn't on the `/ask` allow-list.".
2. `AskConfigStore.disallow` saves whenever allow-list, permission or prompt changed; return value unchanged.
3. `effective_system_prompt`: own prompt applies only while the user is allowed, has the permission and access is on;
   the owner always uses `system_prompt` (owner entries ignored, also in the owner's view). Stale prompts stay on disk.
4. `tests/diff/probes_ask.py` is self-contained (own world/script, public fakes only).
Tests added for each (incl. hand-written file with a prompt for a user without permission, and access off).
Check PASS (709 passed, 1 skipped); check-scope rerun, same areas.

## Reopened: decisions.md 31 (owner's prompt applies to the owner only)
`effective_system_prompt`: owner = `system_prompt` or default; any other user = own prompt (while permitted now) or
DEFAULT_ASK_SYSTEM_PROMPT, never the owner's. Non-owner `/asksystem` view says "built-in default" in that case; owner
texts unchanged. Tests: precedence test updated; `test_the_owners_prompt_never_reaches_other_users` (allowed user with and
without permission, no own prompt, even after another user set theirs); stale-prompt and view tests adjusted.
Approval rows: no row added or changed, because no snapshot item changes (command options/descriptions and store keys are
the same as before); the existing rows still cover everything. Line 31 is not in this worktree's decisions.md copy
(28 lines), so a row citing it would fail the loader here; add one at merge if you want it recorded.
Check PASS (709 passed, 1 skipped); check-scope same 6 areas.
