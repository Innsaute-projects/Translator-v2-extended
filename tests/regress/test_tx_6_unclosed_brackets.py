"""BH-TX-6: a reply made of unclosed brackets is rejected in bounded time (the bracket scan was quadratic)."""
import time

from translatebot.api.parsing import _extract_json


def test_unclosed_brackets_are_unparseable_quickly():
    start = time.monotonic()
    assert _extract_json("Sure: " + "[" * 40000) is None
    assert time.monotonic() - start < 2.0


def test_json_after_a_few_brackets_of_chatter_still_parses():
    assert _extract_json("Notes [1] and [2]: [{\"id\": 0}]") == [1]  # the first complete value wins, as before
