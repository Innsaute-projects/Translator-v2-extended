"""Characterization of cache.py (task 7). Describes current behaviour, odd results included."""
import types

import pytest

from translatebot.cache import BoundedDict, TranslationCache, TranslationResult


def msg(message_id, content="hello"):
    return types.SimpleNamespace(id=message_id, content=content)


def result(translation="Hi", note=""):
    return TranslationResult(translation, note=note)


def test_translation_result_defaults():
    r = TranslationResult("x")
    assert (r.translation, r.source_language, r.note, r.answer, r.failed, r.skipped) == ("x", "unknown", "", "", False, False)


def test_put_then_get_hits_same_object():
    cache = TranslationCache()
    stored = result()
    cache.put(1, "hello", "en", stored, revision=3)
    assert cache.get(msg(1), "en", 3) is stored
    assert len(cache) == 1


def test_get_misses():
    cache = TranslationCache()
    cache.put(1, "hello", "en", result(), 3)
    assert cache.get(msg(2), "en", 3) is None
    assert cache.get(msg(1), "fr", 3) is None
    assert len(cache) == 1  # a plain miss drops nothing


def test_get_with_other_revision_or_edited_text_drops_the_entry():
    cache = TranslationCache()
    cache.put(1, "hello", "en", result("A"), 3)
    assert cache.get(msg(1), "en", 4) is None
    assert len(cache) == 0 and cache.total_chars == 0
    cache.put(1, "hello", "en", result("A"), 3)
    assert cache.get(msg(1, "hello!"), "en", 3) is None
    assert len(cache) == 0 and cache.total_chars == 0


def test_total_chars_counts_translation_note_and_source_text():
    cache = TranslationCache()
    cache.put(1, "abcd", "en", result("xy", note="n"), 0)
    assert cache.total_chars == 2 + 1 + 4
    cache.put(1, "ab", "en", result("x"), 0)  # replacing an entry removes its old size
    assert cache.total_chars == 1 + 0 + 2
    assert len(cache) == 1


def test_one_message_can_hold_several_languages():
    cache = TranslationCache()
    cache.put(1, "t", "en", result("E"), 0)
    cache.put(1, "t", "fr", result("F"), 0)
    assert len(cache) == 2
    assert cache.get(msg(1, "t"), "fr", 0).translation == "F"


def test_entry_count_limit_evicts_least_recently_used():
    cache = TranslationCache(max_entries=2)
    cache.put(1, "t", "en", result("1"), 0)
    cache.put(2, "t", "en", result("2"), 0)
    cache.get(msg(1, "t"), "en", 0)  # touch 1, so 2 is now the oldest
    cache.put(3, "t", "en", result("3"), 0)
    assert cache.get(msg(2, "t"), "en", 0) is None
    assert cache.get(msg(1, "t"), "en", 0) is not None and cache.get(msg(3, "t"), "en", 0) is not None


def test_char_limit_evicts_oldest_and_an_oversize_entry_is_not_stored():
    cache = TranslationCache(max_chars=10)
    cache.put(1, "a", "en", result("12345"), 0)       # 6 chars
    cache.put(2, "b", "en", result("12345"), 0)       # 12 > 10: entry 1 goes
    assert len(cache) == 1 and cache.total_chars == 6
    assert cache.get(msg(2, "b"), "en", 0) is not None
    cache.put(3, "c", "en", result("x" * 50), 0)      # bigger than the whole budget: not stored (BH-ST-14), nothing goes
    assert len(cache) == 1 and cache.total_chars == 6
    assert cache.get(msg(2, "b"), "en", 0) is not None


def test_put_replacing_a_key_moves_it_to_the_newest_position():
    cache = TranslationCache(max_entries=2)
    cache.put(1, "t", "en", result("1"), 0)
    cache.put(2, "t", "en", result("2"), 0)
    cache.put(1, "t", "en", result("1b"), 0)
    cache.put(3, "t", "en", result("3"), 0)
    assert cache.get(msg(2, "t"), "en", 0) is None
    assert cache.get(msg(1, "t"), "en", 0).translation == "1b"


def test_invalidate_removes_every_language_of_one_message():
    cache = TranslationCache()
    cache.put(1, "t", "en", result("E"), 0)
    cache.put(1, "t", "fr", result("F"), 0)
    cache.put(2, "t", "en", result("G"), 0)
    cache.invalidate(1)
    assert len(cache) == 1 and cache.total_chars == len("G") + 1
    cache.invalidate(99)
    assert len(cache) == 1


def test_default_limits_come_from_config():
    from translatebot import config
    cache = TranslationCache()
    assert (cache.max_entries, cache.max_chars) == (config.CACHE_MAX_ENTRIES, config.CACHE_MAX_CHARS)


def test_bounded_dict_keeps_the_most_recent_keys():
    d = BoundedDict(2)
    d.remember("a")
    d.remember("b", 5)
    d.remember("c")
    assert list(d.items()) == [("b", 5), ("c", True)]


def test_bounded_dict_remember_existing_key_refreshes_it_and_overwrites_value():
    d = BoundedDict(2)
    d.remember("a", 1)
    d.remember("b", 2)
    d.remember("a", 3)
    d.remember("c", 4)
    assert dict(d) == {"a": 3, "c": 4}


def test_bounded_dict_plain_assignment_is_not_bounded():
    d = BoundedDict(1)
    d["a"], d["b"] = 1, 2
    assert len(d) == 2
    d.remember("c")
    assert list(d) == ["c"]


def test_bounded_dict_limit_zero_keeps_nothing():
    d = BoundedDict(0)
    d.remember("a")
    assert len(d) == 0


def test_bounded_dict_negative_limit_raises_keyerror_on_remember():
    d = BoundedDict(-1)
    with pytest.raises(KeyError):
        d.remember("a")
