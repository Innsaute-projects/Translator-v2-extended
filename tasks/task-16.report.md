# Task 16 report: per-user /ask system prompts

Approach: the store holds the new data and the precedence rule; `ask.py` only asks it. `AskConfigStore` gains
`user_system_prompts` and `system_user_ids` (old files load unchanged; `dump` always writes both keys), with
`can_set_system_prompt`, `effective_system_prompt` (own > owner's > default), `set_user_system_prompt`,
`grant_system`, `revoke_system`; `disallow` now also drops the user's permission and prompt.

Built
- `translatebot/stores/usage.py` (AskConfigStore only), `translatebot/commands/ask.py`.
- `/asksystem`: no `default_permissions`, description "Set your own /ask system prompt (owner, or users allowed to).";
  owner path and texts unchanged (sets `system_prompt`); permitted users set/view/reset their own (new texts, the view
  names the source); everyone else gets one denial text pointing at `/askallow` with `system:true`.
- `/askallow user remove? system?`: system true = add + grant, false = add if needed + revoke and delete the prompt,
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
- `system:false` on a user not yet listed still adds them to the allow-list (the base action of /askallow); `remove` wins over `system`.
- The permission only counts while the user is allowed and `/askaccess` is on (owner always); `system_override` follows the same rule.
- The owner's `/asksystem` view text is unchanged (no source line); non-owners see their prompt's source.
- `system_override` check uses truthiness, like the existing usage of the option.

Open: `commands/helpers.py` denial text (`_require_ask_access`) is unchanged and still says "add you with `/askallow`".
