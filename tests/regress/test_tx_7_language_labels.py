"""BH-TX-7 (W2-1): model language labels become one code; old by_language rows merge into the normalised keys on load."""
import json

import pytest

from translatebot.api.parsing import _result_from_entry
from translatebot.config import _LANGUAGE_ALIASES, _LANGUAGE_BY_ALIAS, normalize_language, same_language
from translatebot.stores.usage import StatsStore


@pytest.mark.parametrize("label, code", [
    ("fr", "fr"), ("FR", "fr"), ("French", "fr"), ("fra", "fr"), ("fre", "fr"), ("en_US", "en"), ("en-GB", "en"),
    ("eng", "en"), (" Japanese ", "ja"), ("zh", "zh-cn"), ("zh_CN", "zh-cn"), ("Chinese", "zh-cn"),
    ("zh-Hant", "zh-tw"), ("zh_TW", "zh-tw"), ("Traditional Chinese", "zh-tw"), ("Filipino", "tl"),
    ("Latin", "la"), ("la", "la"), ("Esperanto", "eo"), ("ms", "ms"), ("Hausa", "ha"), ("yor", "yo"), ("ga", "ga"),
    ("Norwegian Bokmal", "no"), ("nb", "no"), ("nn", "no"), ("nob", "no"),
    ("Klingon", "unknown"), ("", "unknown"), ("xx", "unknown"), ("unknown", "unknown"), ("x" * 500, "unknown"),
])
def test_normalize_language(label, code):
    assert normalize_language(label) == code


def test_old_by_language_rows_merge_into_normalised_keys_on_load(data_dir):
    rows = {"fr": 5, "French": 2, "FR": 1, "en_US": 4, "Klingon": 3, "???": 1, "la": 2, "Esperanto": 6, "eo": 1}
    (data_dir / "stats.json").write_text(json.dumps({"111": {"total": 25, "by_language": rows}}), encoding="utf-8")
    store = StatsStore()
    assert store.get(111)["by_language"] == {"fr": 8, "en": 4, "unknown": 4, "la": 2, "eo": 7}
    assert store.get(111)["total"] == 25


def test_every_alias_is_unique_to_one_language():
    aliases = [alias for text in _LANGUAGE_ALIASES.values() for alias in text.split()]
    assert len(aliases) == len(set(aliases)) == len(_LANGUAGE_BY_ALIAS) - 2  # minus the "nb"/"nn" merge keys


def test_typed_target_name_matches_the_models_label():
    # /translate language:"english" keeps the typed name as the target; the model answers "English" (-> "en")
    assert same_language("en", "english") and same_language("English", "en_US") and same_language("zh-tw", "Chinese")
    assert not same_language("fr", "english")
    assert not same_language("Klingon", "Vulcan")  # two unrecognised labels are not equal
    result = _result_from_entry({"translation": "Hello", "source_language": "English"}, "helo", "english")
    assert result.skipped and result.source_language == "en"
