"""Characterization of translatebot/prompts.py and translatebot/api/parsing.py (cleanup task 6, area TX).

Written before any cleanup edit. The prompt constants themselves are pinned by tests/snapshots.
"""
import asyncio
import logging

import pytest

from translatebot import config
from translatebot.api.client import _log_request_failure
from translatebot.api.parsing import (
    APIError, TranslationItem, _extract_entries, _extract_json, _is_skip, _is_whole_skip,
    _parse_batch, _prompt_budget, _result_from_entry, _retry_after, batch_budget,
)
from translatebot.cache import TranslationResult
from translatebot.config import cfg
from translatebot.prompts import BATCH_PROMPT, SINGLE_PROMPT, SKIP_SENTINEL, render_prompt


# ---------------------------------------------------------------- prompts

# Task 37 (decisions.md P1, P5): the target language is written as name and code, and the context sentence names
# the server's MAX_CONTEXT_MESSAGES.
_BATCH_LIMIT_5 = ('Each message with an "id" comes with up to 5 earlier messages from its channel (a server setting), '
                  'so a transcript is not always complete: a line like "... 3 more messages ..." marks where messages were left out, and '
                  'what comes before it may be on another topic.')
_SINGLE_LIMIT_0 = "It comes without earlier messages (a server setting)."


def test_render_prompt_plain():
    rendered = render_prompt(BATCH_PROMPT, "en", None, cfg.TRANSLATION_NOTE_PERSONALITY, 5)
    assert rendered == BATCH_PROMPT.replace("{context_limit}", _BATCH_LIMIT_5).replace("{target_language}", "English (en)")
    assert "{target_language}" not in rendered and "Server settings" not in rendered
    assert render_prompt(SINGLE_PROMPT, "ja", [], cfg.TRANSLATION_NOTE_PERSONALITY, 0) == (
        SINGLE_PROMPT.replace("{context_limit}", _SINGLE_LIMIT_0).replace("{target_language}", "Japanese (ja)"))


def test_render_prompt_glossary_and_personality(monkeypatch):
    monkeypatch.setattr(cfg, "TRANSLATION_NOTE_PERSONALITY", "dry")
    rendered = render_prompt("Translate into {target_language}.", "fr", ["Kirito", 'say "hi"', "日本"], cfg.TRANSLATION_NOTE_PERSONALITY, 5)
    assert rendered == (
        "Translate into French (fr).\n\nServer settings:\n"
        '- Write the "note" (never the translation) in a dry tone. The tone never changes the meaning, never '
        "addresses the chat, and never adds a note that wouldn't otherwise be needed.\n"
        '- Never translate or alter these words/names; copy them exactly as they appear: "Kirito", "say \\"hi\\"", "日本".'
    )


def test_render_prompt_glossary_only_and_no_double_substitution():
    rendered = render_prompt("T {target_language}", "{glossary_terms}", ["{personality}"], cfg.TRANSLATION_NOTE_PERSONALITY, 5)
    assert rendered.startswith("T {glossary_terms}\n\nServer settings:\n- ")
    assert rendered.endswith('as they appear: "{personality}".')


def test_render_prompt_personality_only(monkeypatch):
    monkeypatch.setattr(cfg, "TRANSLATION_NOTE_PERSONALITY", "a {target_language} {x}")
    rendered = render_prompt("T {target_language}", "de", None, cfg.TRANSLATION_NOTE_PERSONALITY, 5)
    assert rendered == (
        "T German (de)\n\nServer settings:\n"
        '- Write the "note" (never the translation) in a a {target_language} {x} tone. The tone never changes the '
        "meaning, never addresses the chat, and never adds a note that wouldn't otherwise be needed."
    )


def test_skip_sentinel():
    assert SKIP_SENTINEL == "SKIP"


# ---------------------------------------------------------------- items and budgets

def test_translation_item_size():
    # Task 37 (P5): the request the item would make alone, as JSON, plus ITEM_OVERHEAD_CHARS (40).
    # '{"server": "", "channels": [{"name": "", "transcript": [{"id": 0, "text": "abc"}]}]}' is 84 characters.
    assert TranslationItem("abc").size == 84 + 40
    assert TranslationItem("abc").context == ()


def test_prompt_budget_floor_and_formula(monkeypatch):
    monkeypatch.setattr(cfg, "MAX_CONTEXT_TOKENS", 5000)
    assert _prompt_budget("x" * 100) == 20000 - 100
    assert _prompt_budget("x" * 30000) == 200
    monkeypatch.setattr(cfg, "MAX_CONTEXT_TOKENS", 1)
    assert _prompt_budget("") == 200


def test_batch_budget():
    base = 20000 - len(render_prompt(BATCH_PROMPT, "en", None, cfg.TRANSLATION_NOTE_PERSONALITY, 5))
    assert batch_budget("en", None, cfg.TRANSLATION_NOTE_PERSONALITY, 5) == base
    assert batch_budget("en", ["a"], cfg.TRANSLATION_NOTE_PERSONALITY, 5) == 20000 - len(render_prompt(BATCH_PROMPT, "en", ["a"], cfg.TRANSLATION_NOTE_PERSONALITY, 5))
    assert batch_budget("en", ["a"], cfg.TRANSLATION_NOTE_PERSONALITY, 5) < base


# fit_to_budget is gone (task 37, decisions.md P6: nothing is cut to fit); tests/regress/test_p_*.py covers the
# never-trim behaviour.


# ---------------------------------------------------------------- APIError, retry-after, skip

def test_api_error_fields():
    plain = APIError("boom")
    assert str(plain) == "boom" and plain.status is None and plain.retry_after is None
    full = APIError("slow down", status=429, retry_after=7.5)
    assert (full.status, full.retry_after) == (429, 7.5)
    assert isinstance(full, Exception)


@pytest.mark.parametrize("headers, expected", [
    ({}, None), ({"Retry-After": "12"}, 12.0), ({"Retry-After": "-3"}, 0.0), ({"Retry-After": "soon"}, None),
    ({"Retry-After": "1.5"}, 1.5), ({"Retry-After": ""}, None), ({"Retry-After": "inf"}, 600.0), ({"Retry-After": "1e9"}, 600.0),
    ({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
])
def test_retry_after(headers, expected):
    assert _retry_after(headers) == expected


@pytest.mark.parametrize("value, expected", [
    # W2-2 (BH-TX-8): only the exact marker, in capitals, nothing else once the whitespace is trimmed
    ("SKIP", True), (" SKIP\n", True), ("skip", False), ("Skip!", False), (" Skip. ", False), ('"SKIP"', False),
    ("`SKIP`", False), ("**skip**", False), ("skip!!", False), ("", False), ("SKIPPED", False), ("no skip", False),
    ("S K I P", False), ("...", False),
])
def test_is_skip(value, expected):
    assert _is_skip(value) is expected


def test_is_whole_skip():
    assert _is_whole_skip("SKIP") and _is_whole_skip(" SKIP ")
    assert not _is_whole_skip(" `skip` ") and not _is_whole_skip("skip.")
    assert _is_whole_skip('"SKIP"')                       # a JSON string
    assert _is_whole_skip('{"translations": "SKIP"}')
    assert not _is_whole_skip('{"translations": "skip."}')
    assert not _is_whole_skip('{"translations": []}')
    assert not _is_whole_skip('{"translation": "SKIP"}')   # single-message shape is not a whole-batch skip
    assert not _is_whole_skip('["SKIP"]')
    assert not _is_whole_skip("")
    assert not _is_whole_skip("hello")


# ---------------------------------------------------------------- JSON extraction

@pytest.mark.parametrize("content, expected", [
    ('{"a": 1}', {"a": 1}),
    ('  [1, 2]  ', [1, 2]),
    ('```json\n{"a": 1}\n```', {"a": 1}),
    ('```\n{"a": 1}\n```', {"a": 1}),
    ('```{"a": 1}```', {"a": 1}),
    ('```json\n[{"id": 0}]\n```', [{"id": 0}]),
    ('Sure! {"a": 1} trailing', {"a": 1}),
    ('prefix [1, 2] suffix', [1, 2]),
    ('{"a": 1} {"b": 2}', {"a": 1}),
    ('{bad} {"ok": true}', {"ok": True}),
    ('"just a string"', "just a string"),
    ('42', 42),
    ('', None),
    ('no json here', None),
    ('{"unterminated": ', None),
    ('```json\nnot json\n```', None),
])
def test_extract_json(content, expected):
    assert _extract_json(content) == expected


@pytest.mark.parametrize("content, expected", [
    ('{"translations": [{"id": 0}, "junk", 3, {"id": 1}]}', [{"id": 0}, {"id": 1}]),
    ('[{"id": 0}]', [{"id": 0}]),
    ('{"id": 0, "translation": "x"}', [{"id": 0, "translation": "x"}]),
    ('{"translations": {"id": 5}}', [{"id": 5}]),
    ('{"translations": []}', []),
    ('{"translations": "SKIP"}', None),
    ('{"translations": null}', None),
    ('"string"', None),
    ('not json', None),
    ('[]', []),
    ('[1, 2]', []),
])
def test_extract_entries(content, expected):
    assert _extract_entries(content) == expected


# ---------------------------------------------------------------- result_from_entry

def test_result_from_entry_translated():
    result = _result_from_entry(
        {"translation": " Hello ", "source_language": " fr ", "note": " n ", "answer": " a "}, "Bonjour", "en")
    assert result == TranslationResult("Hello", "fr", "n", "a", failed=False, skipped=False)


def test_result_from_entry_missing_fields():
    result = _result_from_entry({"translation": "Hi"}, "Salut", "en")
    assert result == TranslationResult("Hi", "unknown", "", "")
    assert _result_from_entry({"translation": "Hi", "source_language": None, "note": None}, "x", "en").source_language == "unknown"


def test_result_from_entry_unrecognised_label_is_unknown():  # W2-1 (BH-TX-7): no free text reaches the stats
    result = _result_from_entry({"translation": "Hi", "source_language": "Klingon (heavily misspelled chat slang)"}, "x", "fr")
    assert result.source_language == "unknown" and not result.skipped


def test_result_from_entry_language_name_is_the_target_code():
    # The model names the language instead of giving its code: recognised, and normalised to the code.
    result = _result_from_entry({"translation": "Hi!", "source_language": "English"}, "Hi", "en")
    assert (result.translation, result.source_language, result.skipped) == ("Hi", "en", True)
    other = _result_from_entry({"translation": "Hi!", "source_language": "French"}, "Salut", "en")
    assert (other.translation, other.source_language, other.skipped) == ("Hi!", "fr", False)


def test_result_from_entry_skip_variants_return_original():
    for entry in (
        {"translation": "SKIP", "source_language": "fr", "note": "n"},
        {"translation": " SKIP ", "source_language": "fr"},
        {"translation": "Same text", "source_language": "fr", "note": "n"},   # equals the original
        {"translation": "other", "source_language": "EN-us", "note": "n"},    # source is the target language
    ):
        result = _result_from_entry(entry, "  Same text ", "en")
        assert (result.translation, result.note, result.skipped, result.failed) == ("  Same text ", "", True, False)
    # the answer survives a skip
    assert _result_from_entry({"translation": "SKIP", "answer": "yes"}, "o", "en").answer == "yes"


def test_result_from_entry_empty_translation_fails():
    result = _result_from_entry({"translation": "", "source_language": "ja"}, "x", "en")
    assert result.failed and not result.skipped and result.translation == ""
    assert _result_from_entry({}, "x", "en").failed
    assert _result_from_entry({"translation": None}, "x", "en").failed
    # source_language "unknown" is not the target language
    assert _result_from_entry({"translation": "", "source_language": ""}, "x", "en").source_language == "unknown"


def test_result_from_entry_stringifies_non_strings():
    result = _result_from_entry({"translation": 123, "source_language": ["fr"], "note": 0, "answer": False}, "x", "en")
    assert (result.translation, result.source_language, result.note, result.answer) == ("123", "unknown", "", "")
    assert _result_from_entry({"translation": 0}, "x", "en").failed  # 0 is falsy: treated as empty


def test_result_from_entry_empty_original_is_skipped_by_equal_text():
    result = _result_from_entry({"translation": "", "source_language": "fr"}, "", "en")
    assert result.failed is False and result.skipped is True and result.translation == ""
    # (translation == original.strip() holds for two empty strings: odd, but current behaviour)


# ---------------------------------------------------------------- _parse_batch

def _items(*texts):
    return [TranslationItem(text) for text in texts]


def _tuples(results):
    return [(r.translation, r.source_language, r.note, r.skipped, r.failed) for r in results]


def test_parse_batch_normal():
    reply = ('{"translations": [{"id": 0, "translation": "Hello", "source_language": "fr", "note": ""},'
             ' {"id": 1, "translation": "Bye", "source_language": "es", "note": "slang"}]}')
    assert _tuples(_parse_batch(reply, _items("Bonjour", "Adios"), "en")) == [
        ("Hello", "fr", "", False, False), ("Bye", "es", "slang", False, False)]


def test_parse_batch_whole_skip():
    for reply in ("SKIP", '{"translations": "SKIP"}'):
        assert _tuples(_parse_batch(reply, _items("a b", "c d"), "en")) == [
            ("a b", "unknown", "", True, False), ("c d", "unknown", "", True, False)]


def test_parse_batch_unparseable_fails_everything_and_logs(caplog):
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        results = _parse_batch("not json at all", _items("a", "b"), "en")
    assert _tuples(results) == [("", "unknown", "", False, True)] * 2
    assert "Could not parse translation JSON from model output: not json at all" in caplog.text
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        _parse_batch("x" * 400, _items("a"), "en")
    assert "x" * 300 in caplog.text and "x" * 301 not in caplog.text


def test_parse_batch_missing_entry_fails_and_warns(caplog):  # W2-3 (BH-TX-9)
    reply = '[{"id": 1, "translation": "Bye", "source_language": "de"}]'
    with caplog.at_level(logging.WARNING, logger="translate_bot"):
        results = _parse_batch(reply, _items("Eins", "Zwei"), "en")
    assert _tuples(results) == [("", "unknown", "", False, True), ("Bye", "de", "", False, False)]
    assert "Model returned no entry for item 0; treating it as failed." in caplog.text


def test_parse_batch_single_item_ignores_the_id():
    reply = '{"id": 7, "translation": "Bye", "source_language": "de", "note": "slang"}'
    assert _tuples(_parse_batch(reply, _items("Tschüss"), "en")) == [("Bye", "de", "slang", False, False)]
    # with two items the same single entry is matched by id only
    assert _tuples(_parse_batch(reply, _items("a", "b"), "en")) == [("", "unknown", "", False, True)] * 2


def test_parse_batch_ids_are_coerced_and_junk_ids_ignored():
    reply = ('[{"id": "1", "translation": "B", "source_language": "fr"}, {"translation": "no id"},'
             ' {"id": null, "translation": "n"}, {"id": "x"}, {"id": 0, "translation": "A", "source_language": "fr"}]')
    assert _tuples(_parse_batch(reply, _items("a", "b"), "en")) == [
        ("A", "fr", "", False, False), ("B", "fr", "", False, False)]


def test_parse_batch_duplicate_ids_last_wins_and_extra_ids_ignored():
    reply = ('[{"id": 0, "translation": "first", "source_language": "fr"},'
             ' {"id": 0, "translation": "second", "source_language": "fr"}, {"id": 5, "translation": "x"}]')
    assert _tuples(_parse_batch(reply, _items("a"), "en"))[0][0] == "second"
    assert _tuples(_parse_batch(reply, _items("a", "b"), "en"))[0] == ("second", "fr", "", False, False)


def test_parse_batch_empty_entries_and_empty_items():
    assert _tuples(_parse_batch('{"translations": []}', _items("a"), "en")) == [("", "unknown", "", False, True)]
    assert _parse_batch("[]", [], "en") == []
    assert _parse_batch("SKIP", [], "en") == []


def test_parse_batch_target_language_decides_skips():
    reply = '[{"id": 0, "translation": "Hallo", "source_language": "de"}]'
    assert _parse_batch(reply, _items("Tag"), "en")[0].skipped is False
    assert _parse_batch(reply, _items("Tag"), "de")[0].skipped is True


# ---------------------------------------------------------------- _log_request_failure

def test_log_request_failure(caplog):
    with caplog.at_level(logging.ERROR, logger="translate_bot"):
        _log_request_failure(asyncio.TimeoutError())
        _log_request_failure(APIError("HTTP 500", status=500))
        _log_request_failure(RuntimeError("weird"))
    messages = [record.getMessage() for record in caplog.records]
    assert messages == [
        "API request timed out on every available key",
        "API request failed on every available key: HTTP 500",
        "API request failed: weird",
    ]
    assert caplog.records[2].levelno == logging.ERROR


def test_cooldown_constants():
    assert config.ITEM_OVERHEAD_CHARS == 40 and config.DEFAULT_KEY_INTERVAL == 5.0
    assert (config.ERROR_COOLDOWN, config.RATE_LIMIT_COOLDOWN) == (30.0, 60.0)
    assert (config.MAX_RATE_LIMIT_COOLDOWN, config.MAX_COOLDOWN_WAIT) == (600.0, 30.0)


def test_api_client_constants():
    """CL-TX-2/CL-BT-9 (decisions.md 20): the literals now named in config keep their values."""
    assert (config.API_TIMEOUT_SECONDS, config.TRANSLATION_TEMPERATURE, config.ASK_TEMPERATURE) == (90, 0.2, 0.7)
    assert (config.MIN_ASK_HISTORY_CHARS, config.DEFAULT_MODEL) == (500, "glm-5.2:free")
    assert config.POST_FAILURE_ALERT_INTERVAL == 600.0
