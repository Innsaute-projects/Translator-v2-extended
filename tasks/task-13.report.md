# Task 13 report: bug hunt CM (commands/*, app.py)

Approach: read every function in commands/{__init__,helpers,admin,apikey,ask,moderation,glossary,translate}.py and
app.py after the menu rework, starting from CL-CM-1..5 and the split notes; drove each suspect through the offline
fakes (FakeDiscord.command + fake model). Confirmed bugs are xfail(strict, raises=AssertionError) tests marked
finding(...); correct behaviour next to them is pinned by plain tests. No file under translatebot/ was touched.

Built:
- tasks/findings/CM.md: 17 findings (BH-CM-1..17): 14 confirmed, 1 likely, 2 suspicion; plus Seen in other areas (5) and Fake gaps (1).
  Most important: BH-CM-1 /config by any activated server's admin changes bot-wide settings for all servers
  (multi-server); BH-CM-2 /ask channel_history ignores the user's Read Message History; BH-CM-3 the channel-history
  fence is escapable by a nested closing tag; BH-CM-4 private-thread links crash /translate; BH-CM-5 the glossary
  is unbounded and /glossary list breaks past 2,000 chars.
- All five CL-CM suspected bugs are confirmed: CL-CM-1→BH-CM-2, CL-CM-2→6, CL-CM-3→12, CL-CM-4→11, CL-CM-5→4.
- tests/hunt/CM/test_hunt_{translate,moderation_glossary,ask_admin}.py (19 xfail, 11 pins), test_probes_cm.py (probe self-test).
- tests/diff/probes_cm.py: 5 probes (areas suffixed [cm]) covering the inputs behind BH-CM-1,3,4,5,6,8,11.

Checks:
- scripts/check.sh tests/hunt/CM: PASS (12 passed, 19 xfailed). With --runxfail every xfail fails on its own assertion
  (checked the reasons: AttributeError get_member, HTTP 400 lengths, OverflowError, 'ja'=='en', etc.).
- Every marker has a confirmed entry and every confirmed entry has a marker (scripted diff: MATCH).
- Full scripts/check.sh: PASS (740 passed, 1 skipped, 19 xfailed). No existing test changed.
- check-scope --label task-13 --base 7d31947: UNCHANGED (137 areas).

Scope: no behaviour change; only test, probe and findings files (all within Owns).

Assumptions: the /password split note (right password refused inside the cooldown) is intended (code comment says so),
so it is not a finding; WATCHED_CHANNEL_IDS and rate-limit gaps (BH-CM-16/17) are marked suspicion since the expected
rule needs a user decision.

For the fix waves: fixing BH-CM-4 and BH-CM-9 must also update the pins that record today's behaviour
(tests/pin/CM/test_helpers.py ..._with_attribute_error, tests/pin/CM/test_ask.py::test_whitespace_system_override_sends_an_empty_system_prompt);
the BH-CM-12 fix changes the "44s" in tests/pin/CM/test_translate.py::test_range_success_then_cooldown_text to 45s.
BH-CM-1 belongs with the multi-server work (task 14).
