"""Differential probes for the TX bug hunt (task 10): the inputs behind each finding in tasks/findings/TX.md.

Areas carry the suffix "[tx]". A later fix shows up in check-scope as a CHANGED area for exactly the inputs it touches.
"""

from diff import sigcompat

NUMBER_INPUTS = ["nan", "NaN", "inf", "-inf", "1e999", "1e300", "0", "-0.0"]
RETRY_AFTER = [{"Retry-After": v} for v in ("inf", "nan", "1e9", "-inf", "0", "1_0", " 5 ")]
LABELS = ["English", "english", "en_US", "en-US", "eng", "EN", "fr", "zh-tw", "", "English (heavily misspelled)"]
REPLIES = [
    '{"translations": ["Hello", "World"]}', '{"translations": []}',
    '[{"translation": "A", "source_language": "fr"}, {"translation": "B", "source_language": "fr"}]',
    '[{"id": 1, "translation": "A", "source_language": "fr"}, {"id": 2, "translation": "B", "source_language": "fr"}]',
    '[{"id": 0, "translation": "Skip!", "source_language": "es"}]',
]
DURATIONS = ["0s", "0m", "9" * 30 + "d", "1d", "00005m"]
LINKS = ["https://discord.com/channels/1/2/3?x=1", "<https://discord.com/channels/1/2/3>", "abc456",
         "https://discord.com/channels/1/2/3#top", "1 2 3"]
DETECT = ["just a moment please", "see you later guys", "nice play man", "oh my god no way", "你吃饭了吗朋友",
          "</ask:123456789>", "<t:1700000000:F> <t:1700000000:R>"]
ID_INPUTS = ["²", "٣", "12", "abc"]
EMOJI_INPUTS = ["!!", "日本語", "😀😀", "🌐"]


def _try(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # the type and message are part of the compared behaviour
        return f"{type(exc).__name__}: {exc}"


def _results(results):
    return [(r.translation, r.source_language, r.skipped, r.failed) for r in results]


def _config(ns):
    out = {}
    for name, parse in {"float>0": ns("_number")(float, positive=True), "float>=0": ns("_number")(float, 0),
                        "float 0..1": ns("_number")(float, 0.0, 1.0)}.items():
        out[f"_number[{name}]"] = [repr(_try(parse, raw)) for raw in NUMBER_INPUTS]
    out["_optional_id"] = [_try(ns("_optional_id"), r) for r in ID_INPUTS]
    out["_force_emoji"] = [_try(ns("_force_emoji"), r) for r in EMOJI_INPUTS]
    return out


def _parsing(ns):
    item = ns("TranslationItem")
    out = {}
    out["_retry_after"] = [repr(ns("_retry_after")(h)) for h in RETRY_AFTER]
    out["_result_from_entry[labels]"] = [
        _results([ns("_result_from_entry")({"translation": "Hello there", "source_language": label}, "helo there", "en")])
        for label in LABELS]
    out["_parse_batch[2]"] = [_try(lambda r=r: _results(ns("_parse_batch")(r, [item("a"), item("b")], "en")))
                              for r in REPLIES]
    out["batch_budget[glossary]"] = [sigcompat.batch_budget(ns, "en", terms) for terms in (None, ["x" * 1000] * 20)]
    return out


def _text(ns):
    return {
        "_parse_duration": [repr(_try(ns("_parse_duration"), r)) for r in DURATIONS],
        "_parse_message_link": [_try(ns("_parse_message_link"), r) for r in LINKS],
        "_clean_for_detection": [ns("_clean_for_detection")(t) for t in DETECT],
    }


def _detection(ns):
    cfg = ns("cfg")
    saved = dict(vars(cfg))
    rows = []
    try:
        for target, threshold, minimum in [("en", 0.6, 8), ("en", 0.6, 1), ("fr", 0.6, 8)]:
            cfg.TARGET_LANGUAGE, cfg.LANGDETECT_CONFIDENCE_THRESHOLD, cfg.MIN_TEXT_LENGTH = target, threshold, minimum
            cfg.DETECTION_TARGET_CONFIDENCE = 0.05 if threshold == 0.6 else threshold  # task 38: replaced the old key
            cfg.DETECTION_WORD_MARGIN = 0.0  # task 46: replaced DETECTION_TARGET_CONFIDENCE
            cfg.DETECTION_SENSITIVITY = 0.0  # task 47: replaced DETECTION_WORD_MARGIN
            rows.append([sigcompat.detect_foreign_language(ns, t) for t in DETECT + [
                "wkwk iya bang nanti malam kita main bareng ya"]])
    finally:
        vars(cfg).clear()
        vars(cfg).update(saved)
    return rows


PROBES = {
    "translatebot/config.py:parsers[tx]/*": _config,
    "translatebot/api/parsing.py:parsing[tx]/*": _parsing,
    "translatebot/text.py:helpers[tx]/*": _text,
    "translatebot/text.py:detect_foreign_language[tx]": _detection,
}
