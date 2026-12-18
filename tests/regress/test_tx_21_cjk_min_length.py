"""BH-TX-21 (a duplicate merged into BH-TX-16), W3-D4: MIN_TEXT_LENGTH is not applied to text containing Chinese,
Japanese or Korean characters; the shorthand filter still is."""
import pytest

from translatebot.config import cfg
from translatebot.text import detect_foreign_language


@pytest.mark.parametrize("message, expected", [("我们又输了", "zh-cn"), ("안녕하세요", "ko"), ("またね、明日", "ja")])
def test_short_cjk_text_is_detected(message, expected):
    assert cfg.MIN_TEXT_LENGTH == 8
    assert detect_foreign_language(message, cfg) == expected


def test_short_latin_text_is_still_skipped():
    assert detect_foreign_language("bonjour", cfg) is None  # 7 characters


def test_shorthand_with_a_cjk_character_is_still_skipped():
    assert detect_foreign_language("gg wp ez 好", cfg) is None  # 3 of 4 words are shorthand
