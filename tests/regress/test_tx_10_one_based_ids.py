"""BH-TX-9 / BH-TX-10 (W2-3): ids exactly 1..n are read as shifted by one; otherwise ids are taken as given."""
from translatebot.api.parsing import TranslationItem, _parse_batch


def _reply(*ids):
    entries = ", ".join(f'{{"id": {i}, "translation": "T{i}", "source_language": "fr"}}' for i in ids)
    return f"[{entries}]"


def _items(n):
    return [TranslationItem(f"m{i}") for i in range(n)]


def test_ids_one_to_n_are_read_as_zero_to_n_minus_one():
    assert [r.translation for r in _parse_batch(_reply(1, 2, 3), _items(3), "en")] == ["T1", "T2", "T3"]


def test_ids_that_are_not_exactly_one_to_n_are_taken_as_given():
    # {1, 2} for three items is not 1..3: item 0 has no entry (fails), items 1 and 2 are matched by their ids
    results = _parse_batch(_reply(1, 2), _items(3), "en")
    assert [(r.translation, r.failed) for r in results] == [("", True), ("T1", False), ("T2", False)]
