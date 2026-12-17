"""Differential probes for the TX cleanup (task 6): config parsers, text helpers, prompt rendering, reply parsing.

Areas carry the suffix "[pin]" so they never collide with the kickoff probes in probes_core.py.
Each probe feeds the same inputs to the baseline and to the current checkout; check-scope compares the reprs.
"""

from diff import sigcompat

LANGUAGE_INPUTS = ["", "en", " FR ", "fr-CA", "zh-cn", "zh", "pt-br", "xx", "english", "zh-tw"]
NUMBER_INPUTS = ["", "0", "1", "-1", "0.5", "1.0", "1.5", "abc", "nan", "inf", " 7 ", "5000", "1e2"]
EMOJI_INPUTS = ["🌐", " 🌐 ", "❤️", "<:x:123>", "<a:y:1>", "<:x:abc>", "a", "1", "two words", "x" * 17, "off", "NONE", "", "é"]
ID_INPUTS = ["", "0", "12", " 34 ", "-5", "1.5", "abc", "off", "False", "007", "²"]
PERSONALITY_INPUTS = ["", "none", "Default", "  pirate   talk ", "x" * 250, "x" * 251]
SHORTHAND_INPUTS = ["", "gg wp", "gg wp ez hello", "lol that was great", "12345", "!!!", "don't", "k", "hello world"]
SKIP_INPUTS = ["SKIP", " skip. ", '"SKIP"', "`skip`", "**SKIP**", "", "SKIPPED", "no skip", "S K I P"]
JSON_INPUTS = [
    '{"a": 1}', '```json\n{"a": 1}\n```', '```{"a": 1}```', 'Sure! [1, 2] trailing', '{bad} {"ok": true}',
    '"str"', "42", "", "none", '{"unterminated": ', '```json\nnot json\n```',
    '{"translations": [{"id": 0}, "junk", 3]}', '{"translations": {"id": 5}}', '{"translations": "SKIP"}',
    '{"translations": null}', "[]", '{"id": 0, "translation": "x"}', '"SKIP"', "SKIP", '["SKIP"]',
]
ENTRIES = [
    {"translation": " Hello ", "source_language": " fr ", "note": " n ", "answer": " a "},
    {"translation": "Hi"},
    {"translation": "SKIP", "source_language": "fr", "note": "n"},
    {"translation": "Same text", "source_language": "fr"},
    {"translation": "x", "source_language": "EN-us"},
    {"translation": "", "source_language": "ja"},
    {"translation": None}, {"translation": 123, "source_language": ["fr"], "note": 0}, {},
    {"translation": "Hi", "source_language": "English (heavily misspelled chat slang)"},
]
PARSE_REPLIES = JSON_INPUTS + [
    '[{"id": "1", "translation": "B", "source_language": "fr"}, {"translation": "no id"}, {"id": "x"},'
    ' {"id": 0, "translation": "A", "source_language": "fr"}]',
    '[{"id": 0, "translation": "first", "source_language": "fr"}, {"id": 0, "translation": "second", "source_language": "fr"}]',
]
TRUNCATE_CASES = [("abcdef", n) for n in (-2, 0, 1, 3, 4, 5, 6, 7)] + [("", 0), ("", 5)]
CHUNK_CASES = [([], 4000), (["a", "b"], 4000), (["aa", "bb"], 6), (["aa", "bb"], 5), (["x" * 10], 4), (["", ""], 1),
               (["a" * 30, "b" * 30, "c" * 50, "d"], 64)]
LINK_INPUTS = ["https://discord.com/channels/111/3001/555", "555", " 777 ", "https://discord.com/channels/@me/3001/555",
               "https://discord.com/channels/111/3001/555/", "nonsense", "", "abc123", "12/34"]
DURATION_INPUTS = ["30m", "2h", "7d", "10s", " 3H ", "0m", "", "5", "1w", "1.5h", "-5m", "5 m", "1h30m"]
DETECT_INPUTS = [
    "hello there, how is everyone doing today?", "bonjour tout le monde, comment allez-vous aujourd'hui ?",
    "こんにちは、今日はみんな元気ですか？", "hola amigos, vamos a jugar esta noche", "gg wp ez", "lol", "", "1234 5678 9012",
    "short", "bonjour <@123> `code`", "wkwk iya bang nanti malam kita main bareng ya",
    "Ich habe keine Ahnung, was hier los ist, ehrlich gesagt.",
]


def _try(function, raw):
    try:
        return function(raw)
    except ValueError as exc:
        return f"ValueError: {exc}"


def _parsers(ns):
    out = {}
    out["_language_code"] = [_try(ns("_language_code"), r) for r in LANGUAGE_INPUTS]
    out["_base_language"] = [ns("_base_language")(r) for r in LANGUAGE_INPUTS]
    out["same_language"] = [ns("same_language")(a, b) for a in ("zh", "en", "") for b in ("zh-cn", "EN", "")]
    for name, kwargs in {"int": (int,), "int>=1": (int, 1), "float>0": (float,), "float 0..1": (float, 0.0, 1.0),
                         "float>=0": (float, 0)}.items():
        parse = ns("_number")(*kwargs, positive=name == "float>0")
        out[f"_number[{name}]"] = [_try(parse, r) for r in NUMBER_INPUTS]
    out["_choice"] = [_try(ns("_choice")("low", "medium", "high"), r) for r in ["low", " HIGH ", "x", ""]]
    out["_flag"] = [_try(ns("_flag"), r) for r in ["1", "true", " YES ", "on", "0", "off", "", "ture", "enabled"]]
    out["_optional_id"] = [_try(ns("_optional_id"), r) for r in ID_INPUTS]
    out["_personality"] = [_try(ns("_personality"), r) for r in PERSONALITY_INPUTS]
    out["_force_emoji"] = [_try(ns("_force_emoji"), r) for r in EMOJI_INPUTS]
    return out


def _config_state(ns):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    rows = []
    try:
        for age, window, mode, channel in [(30, 5, "same_channel", None), (1, 2, "same_channel", None),
                                           (2, 2, "dedicated_channel", None), (2, 2, "dedicated_channel", 7)]:
            cfg.MAX_BATCH_AGE_SECONDS, cfg.BATCH_WINDOW_SECONDS = age, window
            cfg.OUTPUT_MODE, cfg.TRANSLATIONS_CHANNEL_ID = mode, channel
            rows.append(sigcompat.config_problems(ns))
        cfg.TRANSLATIONS_CHANNEL_ID, cfg.ASK_DAILY_LIMIT, cfg.ENABLE_REASONING = None, 0, False
        rows.append([ns("display_setting")(setting) for setting in ns("SETTINGS").values()])
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)
    return rows


def _text_helpers(ns):
    out = {}
    out["_clean_for_detection"] = [ns("_clean_for_detection")(t) for t in DETECT_INPUTS + [
        "see https://example.com/a?b=1 and www.foo.org <@123> <#456> <@!7> <@&8> <:smile:9> <a:wave:10> `x = 1`\n\n```py\ncode\n```  end",
        "`unclosed", "<@abc> <:x:y>"]]
    out["_is_shorthand"] = [ns("_is_shorthand")(t) for t in SHORTHAND_INPUTS]
    out["SHORTHAND_WORDS"] = sorted(ns("SHORTHAND_WORDS"))
    out["_emoji_key"] = [ns("_emoji_key")(e) for e in EMOJI_INPUTS]
    out["_parse_duration"] = [ns("_parse_duration")(r) for r in DURATION_INPUTS]
    out["_parse_message_link"] = [ns("_parse_message_link")(r) for r in LINK_INPUTS]
    out["_truncate"] = [ns("_truncate")(t, n) for t, n in TRUNCATE_CASES]
    out["_chunk_lines"] = [ns("_chunk_lines")(lines, limit) for lines, limit in CHUNK_CASES]
    out["_chunk_lines[default]"] = ns("_chunk_lines")(["a", "b"])
    out["_normalize_language_arg"] = [ns("_normalize_language_arg")(r) for r in [None, "", "  A  b ", "x" * 30, "X" * 31]]
    return out


def _detection_with_settings(ns):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    rows = []
    try:
        for target, threshold, minimum in [("en", 0.6, 8), ("fr", 0.6, 8), ("fr-ca", 0.6, 8), ("en", 1.0, 8),
                                           ("en", 0.0, 1), ("ja", 0.5, 3)]:
            cfg.TARGET_LANGUAGE, cfg.LANGDETECT_CONFIDENCE_THRESHOLD, cfg.MIN_TEXT_LENGTH = target, threshold, minimum
            rows.append([sigcompat.detect_foreign_language(ns, t) for t in DETECT_INPUTS])
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)
    return rows


def _channel_watch(ns):
    class Chan:
        def __init__(self, id=None, parent_id=None):
            if id is not None:
                self.id = id
            if parent_id is not None:
                self.parent_id = parent_id

    text_module = __import__(ns("_channel_is_watched").__module__, fromlist=["_"])
    watched = text_module.WATCHED_CHANNEL_IDS
    saved = set(watched)
    rows = []
    try:
        for ids in (set(), {10, 20}):
            watched.clear()
            watched.update(ids)
            rows.append([ns("_channel_is_watched")(c) for c in
                         (Chan(10), Chan(99, 20), Chan(99, 98), Chan(99), object(), None)])
    finally:
        watched.clear()
        watched.update(saved)
    return rows


def _prompts(ns):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    rows = []
    try:
        for personality in ("", "dry", "a {target_language} {x}"):
            cfg.TRANSLATION_NOTE_PERSONALITY = personality
            for template in (ns("BATCH_PROMPT"), ns("SINGLE_PROMPT"), "T {target_language}"):
                for terms in (None, [], ["Kirito", 'say "hi"', "日本", "{personality}"]):
                    rows.append(sigcompat.render_prompt(ns, template, "{glossary_terms}" if terms else "fr", terms))
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)
    return rows


def _budgets(ns):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    item = ns("TranslationItem")
    rows = []
    try:
        for tokens in (5000, 1):
            cfg.MAX_CONTEXT_TOKENS = tokens
            rows.append([ns("_prompt_budget")(s) for s in ("", "x" * 100, "x" * 30000)])
            rows.append([sigcompat.batch_budget(ns, "en", None), sigcompat.batch_budget(ns, "ja", ["a", "b"])])
        sets = [[item("hello", "ctx"), item("bye")],
                [item("x" * 500, "c" * 100), item("y" * 100, "d" * 100)],
                [item("x" * 100, "c" * 50)], []]
        for items in sets:
            rows.append([ns("fit_to_budget")(items, budget) for budget in (10000, 400, 100, 10, 0)])
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)
    return rows


def _results(results):
    return [(r.translation, r.source_language, r.note, r.answer, r.skipped, r.failed) for r in results]


def _parsing(ns):
    item = ns("TranslationItem")
    out = {}
    out["_retry_after"] = [ns("_retry_after")(h) for h in
                           [{}, {"Retry-After": "12"}, {"Retry-After": "-3"}, {"Retry-After": "soon"},
                            {"Retry-After": ""}, {"Retry-After": "inf"}, {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}]]
    out["_is_skip"] = [ns("_is_skip")(v) for v in SKIP_INPUTS]
    out["_extract_json"] = [ns("_extract_json")(c) for c in JSON_INPUTS]
    out["_extract_entries"] = [ns("_extract_entries")(c) for c in JSON_INPUTS]
    out["_is_whole_skip"] = [ns("_is_whole_skip")(c) for c in JSON_INPUTS + SKIP_INPUTS]
    out["_result_from_entry"] = [(_results([ns("_result_from_entry")(e, o, t)])) for e in ENTRIES
                                 for o, t in (("  Same text ", "en"), ("", "de"))]
    out["_parse_batch[1]"] = [_results(ns("_parse_batch")(r, [item("Bonjour")], "en")) for r in PARSE_REPLIES]
    out["_parse_batch[2]"] = [_results(ns("_parse_batch")(r, [item("Bonjour"), item("Hola")], "de")) for r in PARSE_REPLIES]
    out["_parse_batch[0]"] = [_results(ns("_parse_batch")(r, [], "en")) for r in PARSE_REPLIES]
    out["TranslationItem.size"] = [item("abc").size, item("abc", "xy").size]
    err = ns("APIError")("m", status=429, retry_after=2.5)
    out["APIError"] = (str(err), err.status, err.retry_after, ns("APIError")("x").status)
    return out


PROBES = {
    "translatebot/config.py:parsers[pin]/*": _parsers,
    "translatebot/config.py:config_problems+display_setting[pin]": _config_state,
    "translatebot/text.py:helpers[pin]/*": _text_helpers,
    "translatebot/text.py:detect_foreign_language[pin]": _detection_with_settings,
    "translatebot/text.py:_channel_is_watched[pin]": _channel_watch,
    "translatebot/prompts.py:render_prompt[pin]": _prompts,
    "translatebot/api/parsing.py:budgets[pin]": _budgets,
    "translatebot/api/parsing.py:parsing[pin]/*": _parsing,
}
