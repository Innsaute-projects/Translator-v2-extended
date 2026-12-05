# Task 10 progress (TX bug hunt), stopped at usage limit

State: all in-scope code read (config.py, text.py, prompts.py, api/parsing.py, plus consumers in api/client.py, bot/core.py, commands/admin|moderation|translate|helpers). Candidates probed with a scratch test (deleted). NO test files, findings file or probes written yet. Nothing to commit but this file.

## Next
1. Write tests in `tests/hunt/TX/` (test_hunt_config.py, test_hunt_text.py, test_hunt_parsing.py). Marker: `@pytest.mark.finding("BH-TX-n")` + `@pytest.mark.xfail(strict=True, raises=<AssertionError or the real exception>, reason="BH-TX-n")`. Passing tests pin correct behaviour (e.g. thresholds reject nan, _retry_after("nan") -> 0.0, unparseable reply -> failed).
2. Write `tasks/findings/TX.md` (format in plan.md "Findings format"), with `## Seen in other areas` and `## Fake gaps`.
3. Optional `tests/diff/probes_tx.py` (area keys suffixed `[tx]`; model on probes_pin_tx.py), then `scripts/check.sh tests/hunt/TX`, full `scripts/check.sh`, `scripts/check-scope.sh --label task-10 --base 7d31947`, commit, report (tasks/task-10.report.md), log `built`.
Test tools: `flow_bot`, `fake_discord.command("config", interaction, key=, value=)` (admin = member_of(111,205)), `data_dir`, `config.ENV_FILE` (private per test, contains DISCORD_BOT_TOKEN=test-token). Client test: `ApiKeyStore()` + `TranslationAPIClient(store, async_alert)`, see tests/pin/BT/test_client.py.

## Planned findings (most severe first) and what was confirmed
1 BH-TX-1 security: `load_dotenv(ENV_FILE)` in config.py interpolates `${VAR}`; /config writes the typed value (set_key quotes it, interpolation still applies). `/config TRANSLATION_NOTE_PERSONALITY "${DISCORD_BOT_TOKEN} tone"` then `dotenv_values(ENV_FILE)[key]` is "test-token tone"; after restart an admin can read the token with /config view and it goes into model prompts. Test: via real command, assert value round-trips literally. (Checked: python-dotenv escapes backslashes, no corruption there.)
2 BH-TX-2 crash: `_number` accepts nan (positive/min checks never fire) and inf/1e999 (confirmed standalone); asyncio.sleep(nan) raises ValueError "Invalid delay: NaN" (batch flush task dies, messages lost); config_problems blind to nan. Related CL-TX-4. Passing pin: threshold parser (0..1) rejects nan.
3 BH-TX-3 crash: `_retry_after` returns inf for "inf", 1e9 for "1e9" (nan -> 0.0); `_record_failure` with inf: `int(inf//60)` raises ValueError before cooldown_until is set; huge finite not capped to MAX_RATE_LIMIT_COOLDOWN. Client part is BT scope (note under Seen). Related CL-TX-5.
4 BH-TX-4 crash/ux: `_parse_duration("0m")` -> 0 (mute "succeeds" but is instantly expired); "9"*400+"d" -> int, then MuteStore.mute raises OverflowError; "9"*5000+"d" raises ValueError (4300-digit limit). Expected: None. Flow: /autotranslate mute duration "0m".
5 BH-TX-5 crash/ux: `_id_set("1,abc")` raises bare ValueError at import (CL-TX-7; also int() settings). Test: `_id_set` with monkeypatch.setenv, xfail raises=ValueError.
6 BH-TX-6 crash (unlikely): `_extract_json("Sure: "+"["*70000+"]"*70000)` raises RecursionError (not caught: only ValueError); unclosed "["*40000 takes ~10 s (quadratic raw_decode scan). 10000 nested is fine.
7 BH-TX-7 wrong-result (CL-TX-6): `_result_from_entry` with source_language "English", "en_US", "eng" is not treated as target "en" (only "EN", "en-US" work); labels unnormalised so stats keys fragment and are model-controlled/unbounded (abuse, low). Fix idea: normalise `_`->`-`, name/ISO 639-2 -> code table.
8 BH-TX-8 wrong-result: `_is_skip` treats a real translation "Skip!" as SKIP -> `_result_from_entry({"translation":"Skip!","source_language":"es"}, "¡Saltar!", "en").skipped` is True.
9 BH-TX-9 wrong-result: `_parse_batch('{"translations": ["Hello","World"]}', 2 items)` and id-less entry lists / empty list give all items skipped (not failed); no positional fallback.
10 BH-TX-10 wrong-result (hardening): 1-based ids {1,2} for 2 items: item 0 skipped, item 1 gets item 0's translation "A".
11 BH-TX-11 wrong-result: `_prompt_budget` floor 200; a large glossary (render_prompt has no cap; GlossaryStore.add unlimited, CM/ST) makes `batch_budget("en", ["x"*1000]*20)` == 200, so every message is truncated. Test: huge glossary, fit_to_budget keeps a 500-char text intact (expected).
12 BH-TX-12 wrong-result/perf: short English chat detected foreign at p>=0.6 (seed 0): "just a moment please"->fr, "see you later guys"->af, "nice play man"->tl, "oh my god no way"->cy (4 of 25 sampled). Costs an API call; model then SKIPs.
13 BH-TX-13 wrong-result: `_parse_message_link`: "https://discord.com/channels/1/2/3?x=1" -> (None, 1) (wrong message 1); "<https://discord.com/channels/1/2/3>" -> None; "abc456" -> (None, 456). Expected (2,3), (2,3), None.
14 BH-TX-14 wrong-result (won't-fix candidate, CL-TX-8): Indonesian "wkwk iya bang nanti malam kita main bareng ya" -> tl at 0.857 vs id 0.143, so a margin rule cannot help; other Indonesian sentences detect fine (id >= 0.71). Test xfail expecting "id".
15 BH-TX-15 abuse (likely, no test): `language` option (<=30 chars, any text) is substituted into the system prompt; not validated as a language.
16 BH-TX-16 ux: MIN_TEXT_LENGTH counts characters, so "你吃饭了吗朋友" (7 chars) returns None though langdetect says zh-cn 0.99.
17 BH-TX-17 ux: `_force_emoji` accepts "!!", "😀😀", "日本語" (not a single emoji; reaction can never match).
18 BH-TX-18 ux: `_optional_id("²")` leaks Python text "invalid literal for int() with base 10: '²'" (isdigit vs int).
19 BH-TX-19 cleanup/perf: `_clean_for_detection` keeps `<t:1700000000:R>` and `</ask:123456789>`; "</ask:123456789>" detected "et", two timestamps "sq" -> API call wasted.
20 BH-TX-20 multi-server (suspicion, no test): TARGET_LANGUAGE, WATCHED_CHANNEL_IDS, all 16 SETTINGS are process-global; detect_foreign_language/render callers take no guild. Dedicated channel already guarded (core.py:485 serves only its own server) so no content leak.
Dropped: fit_to_budget overhead (+40 chars/item only when one item exceeds budget; batching packs by size, negligible); /config .env backslash corruption (not real).

## Seen in other areas (to write)
- commands/admin.py:config_command: `/config` needs only guild admin but changes bot-wide settings (BT/CM, multi-server).
- api/client.py:_record_failure: no clamp of retry_after, int(nan) in alert (BT).
- stores/guild.py:GlossaryStore.add: no cap on term count or length (ST).
- commands/moderation.py:autotranslate_mute: reply says muted for "0m" though nothing is muted (CM).
- stores usage: by_language key is model-controlled free text, unbounded (ST).
- The split note about the 39-char stats label: current code cuts to 16; label came from older code.

## Last checks
None run on final code (scratch tests only; deleted). `scripts/setup.sh` done; log `launched` written.
