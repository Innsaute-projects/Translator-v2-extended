"""BH-TX-6: a reply made of unclosed brackets is rejected in bounded time (the bracket scan was quadratic)."""
import time

from translatebot.api.parsing import _extract_json


def test_unclosed_brackets_are_unparseable_quickly():
    start = time.monotonic()
    assert _extract_json("Sure: " + "[" * 40000) is None
    assert time.monotonic() - start < 2.0


def test_json_after_many_cheap_failing_brackets_still_parses():
    assert _extract_json("Notes " + "[a] " * 100 + '{"id": 0}') == {"id": 0}
