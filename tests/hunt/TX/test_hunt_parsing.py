"""Bug hunt TX: translatebot/api/parsing.py (model-reply parsing, budgets) and prompt rendering.
Findings are in tasks/findings/TX.md. Tests without a marker pin correct behaviour."""
import math
import time

import pytest

from translatebot.api.client import TranslationAPIClient
from translatebot.api.keys import ApiKeyStore
from translatebot.api.parsing import (
    APIError, TranslationItem, _extract_json, _parse_batch, _result_from_entry, _retry_after, batch_budget,
    fit_to_budget,
)
from translatebot.config import MAX_RATE_LIMIT_COOLDOWN, cfg
from translatebot.prompts import render_prompt, SINGLE_PROMPT


def item(text):
    return TranslationItem(text)


# --- BH-TX-3: Retry-After inf / huge ---

@pytest.mark.finding("BH-TX-3")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-3")
def test_retry_after_is_never_infinite():
    value = _retry_after({"Retry-After": "inf"})
    assert value is None or math.isfinite(value)


def test_retry_after_nan_and_negative_and_text():
    assert _retry_after({"Retry-After": "nan"}) == 0.0
    assert _retry_after({"Retry-After": "-5"}) == 0.0
    assert _retry_after({"Retry-After": "soon"}) is None
    assert _retry_after({"Retry-After": "12"}) == 12.0


class _Alerts(list):
    async def __call__(self, text):
        self.append(text)


@pytest.fixture
def client(data_dir):
    cfg.API_CALL_INTERVAL_SECONDS = 0.0
    return TranslationAPIClient(ApiKeyStore(), _Alerts())


@pytest.mark.finding("BH-TX-3")
@pytest.mark.xfail(strict=True, raises=ValueError, reason="BH-TX-3")
async def test_record_failure_with_infinite_retry_after_cools_the_key_down(client):
    key = client.keys.keys[0]
    await client._record_failure(key, APIError("HTTP 429", 429, float("inf")))
    assert math.isfinite(key.cooldown_until)


@pytest.mark.finding("BH-TX-3")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-3")
async def test_record_failure_caps_a_huge_retry_after(client):
    key = client.keys.keys[0]
    await client._record_failure(key, APIError("HTTP 429", 429, 1e9))
    assert key.cooldown_until - time.monotonic() <= MAX_RATE_LIMIT_COOLDOWN + 1


# --- BH-TX-6: pathological replies ---

@pytest.mark.finding("BH-TX-6")
@pytest.mark.xfail(strict=True, raises=RecursionError, reason="BH-TX-6")
def test_deeply_nested_reply_is_unparseable_not_a_crash():
    assert _extract_json("Sure: " + "[" * 70000 + "]" * 70000) is None


@pytest.mark.finding("BH-TX-6")
@pytest.mark.xfail(strict=True, raises=RecursionError, reason="BH-TX-6")
def test_deeply_nested_reply_fails_the_batch_cleanly():
    [result] = _parse_batch("[" * 70000 + "]" * 70000, [item("a")], "en")
    assert result.failed


def test_unparseable_reply_fails_every_item():
    results = _parse_batch("sorry, I can't do that", [item("a"), item("b")], "en")
    assert [r.failed for r in results] == [True, True]


# --- BH-TX-7: the source language is taken literally ---

@pytest.mark.finding("BH-TX-7")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-7")
@pytest.mark.parametrize("label", ["English", "en_US", "eng"])
def test_source_language_that_names_the_target_counts_as_the_target(label):
    result = _result_from_entry({"translation": "Hello there", "source_language": label}, "helo there", "en")
    assert result.skipped


@pytest.mark.parametrize("label", ["en", "EN", "en-US"])
def test_source_language_code_of_the_target_is_skipped(label):
    result = _result_from_entry({"translation": "Hello there", "source_language": label}, "helo there", "en")
    assert result.skipped


# --- BH-TX-8: a translation that is the word "skip" ---

@pytest.mark.finding("BH-TX-8")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-8")
def test_translation_that_is_the_word_skip_is_a_translation():
    result = _result_from_entry({"translation": "Skip!", "source_language": "es"}, "¡Saltar!", "en")
    assert not result.skipped and result.translation == "Skip!"


# --- BH-TX-9: a reply that parses but has no usable entries ---

@pytest.mark.finding("BH-TX-9")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-9")
@pytest.mark.parametrize("reply", [
    '{"translations": ["Hello", "World"]}',
    '{"translations": []}',
    '[{"translation": "A", "source_language": "fr"}, {"translation": "B", "source_language": "fr"}]',
])
def test_reply_without_usable_entries_is_not_reported_as_already_translated(reply):
    results = _parse_batch(reply, [item("a"), item("b")], "en")
    # either each item got its translation, or the call counts as failed; "skipped" says "already in English"
    assert not any(r.skipped for r in results)


def test_item_missing_from_the_reply_is_skipped():
    results = _parse_batch('[{"id": 0, "translation": "A", "source_language": "fr"}]', [item("a"), item("b")], "en")
    assert [r.skipped for r in results] == [False, True]


# --- BH-TX-10: ids counted from 1 shift every translation by one message ---

@pytest.mark.finding("BH-TX-10")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-10")
def test_one_based_ids_do_not_hand_item_0s_translation_to_item_1():
    reply = ('[{"id": 1, "translation": "A", "source_language": "fr"},'
             ' {"id": 2, "translation": "B", "source_language": "fr"}]')
    first, second = _parse_batch(reply, [item("a"), item("b")], "en")
    assert second.translation != "A"


# --- BH-TX-11: a big glossary squeezes the message budget to its floor ---

@pytest.mark.finding("BH-TX-11")
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BH-TX-11")
def test_big_glossary_does_not_truncate_every_message():
    terms = ["x" * 1000] * 20
    assert batch_budget("en", terms) > 200
    [(text, _)] = fit_to_budget([item("m" * 500)], batch_budget("en", terms))
    assert len(text) == 500


def test_budget_without_glossary_is_large_and_floor_is_200():
    assert batch_budget("en", None) > 10000
    cfg.MAX_CONTEXT_TOKENS = 1
    assert batch_budget("en", None) == 200


# --- BH-TX-15: the `language` option goes into the system prompt as typed ---
# (no test: whether free text is wanted there is a product decision; see the finding)

def test_language_is_substituted_into_the_system_prompt():
    assert "into klingon at" in render_prompt(SINGLE_PROMPT, "klingon", None)
