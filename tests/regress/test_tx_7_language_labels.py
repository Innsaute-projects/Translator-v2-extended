"""BH-TX-7 (W2-1): model language labels become one code; old by_language rows merge into the normalised keys on load."""
import json

import pytest

from translatebot.config import normalize_language
from translatebot.stores.usage import StatsStore


@pytest.mark.parametrize("label, code", [
    ("fr", "fr"), ("FR", "fr"), ("French", "fr"), ("fra", "fr"), ("fre", "fr"), ("en_US", "en"), ("en-GB", "en"),
    ("eng", "en"), (" Japanese ", "ja"), ("zh", "zh-cn"), ("zh_CN", "zh-cn"), ("Chinese", "zh-cn"),
    ("zh-Hant", "zh-tw"), ("zh_TW", "zh-tw"), ("Traditional Chinese", "zh-tw"), ("Filipino", "tl"),
    ("Klingon", "unknown"), ("", "unknown"), ("xx", "unknown"), ("unknown", "unknown"), ("x" * 500, "unknown"),
])
def test_normalize_language(label, code):
    assert normalize_language(label) == code


def test_old_by_language_rows_merge_into_normalised_keys_on_load(data_dir):
    rows = {"fr": 5, "French": 2, "FR": 1, "en_US": 4, "Klingon": 3, "???": 1}
    (data_dir / "stats.json").write_text(json.dumps({"111": {"total": 16, "by_language": rows}}), encoding="utf-8")
    store = StatsStore()
    assert store.get(111)["by_language"] == {"fr": 8, "en": 4, "unknown": 4}
    assert store.get(111)["total"] == 16
