"""W4-D1/D2 (task 46): when lingua calls a message foreign, its words are compared in word lists: the message is left alone
when they are at least DETECTION_WORD_MARGIN powers of ten more common in the target language than in the detected one."""
import pytest

from translatebot import text
from translatebot.config import cfg
from translatebot.text import _word_frequency, _word_list, _words, detect_foreign_language


@pytest.mark.parametrize("message", [
    "oh my god no way", "thnaks bro", "taht was so good", "im gonna slepe",  # typos
    "wassup gang", "omggg yesss", "holy moly",                               # slang and stretched words
    "yamal is insane",                                                       # a name
])
def test_english_that_lingua_calls_foreign_is_left_alone(message):
    detector = text._language_detector()
    assert detector.detect_language_of(text._without_shorthand(message)).iso_code_639_1.name != "EN"
    assert detect_foreign_language(message, cfg) is None


@pytest.mark.parametrize("message, expected", [
    # Above 0.025 confidence in English, so skipped by the old setting at the owner's value.
    ("me voy a dormir, buenas noches", "es"), ("eso fue increíble hermano", "es"),
    ("bonne nuit tout le monde", "fr"), ("on a encore perdu", "fr"), ("das war gut", "de"),
    ("ang bobo ng teammate ko kanina", "tl"),  # English words mixed in
])
def test_short_foreign_messages_are_detected(message, expected):
    assert detect_foreign_language(message, cfg) == expected


def test_a_higher_margin_translates_more_and_a_lower_one_less(monkeypatch):
    assert detect_foreign_language("wassup gang", cfg) is None  # hardly more common in English than in Tagalog
    monkeypatch.setattr(cfg, "DETECTION_WORD_MARGIN", 0.5)
    assert detect_foreign_language("wassup gang", cfg) == "tl"
    monkeypatch.setattr(cfg, "DETECTION_WORD_MARGIN", -3.0)
    assert detect_foreign_language("das war gut", cfg) is None


def test_linguas_verdict_stands_without_evidence_for_the_target(monkeypatch):
    assert detect_foreign_language("haaland hattrick", cfg) == "no"  # no word is common English
    assert detect_foreign_language("ありがとう bro", cfg) == "ja"      # the script rules English out, whatever "bro" is
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "la")                # Latin has no word list
    assert detect_foreign_language("das war gut", cfg) == "de"


def test_the_check_works_for_another_target_language(monkeypatch):
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "fr")
    assert detect_foreign_language("il est trop fort ce mec", cfg) is None  # lingua says Esperanto
    assert detect_foreign_language("that was actually insane", cfg) == "en"


def test_words_are_lowercase_letters_with_marks_and_inner_apostrophes():
    assert _words("Don’t STOP, 'mag-host' 2day ❤️ !!") == ["don't", "stop", "mag", "host", "day"]
    assert _words("सब लोग कैसे हैं") == ["सब", "लोग", "कैसे", "हैं"]
    assert _words("123 !!") == []


def test_word_frequency_of_stretched_and_apostrophe_words():
    words = {"so": 6.0, "good": 5.5, "c": 5.0, "est": 6.5}
    assert [_word_frequency(w, words) for w in ("so", "sooooo", "goooood", "c'est", "x'est", "nope")] == [
        6.0, 6.0, 5.5, 5.0, 0.0, 0.0]


def test_word_lists_exist_where_a_language_has_one():
    assert _word_list("en")["the"] > _word_list("en")["game"] > 3
    assert _word_list("nn") == _word_list("nb") and _word_list("hr") == _word_list("bs") and _word_list("tl")
    assert [_word_list(code) for code in ("ja", "ko", "zh", "sr", "la", "zu")] == [None] * 6


def test_only_the_most_recent_word_lists_stay_loaded():
    for code in ("en", "de", "fr", "es", "it", "pt", "nl", "pl", "sv", "da", "fi", "tr"):
        _word_list(code)
    assert _word_list.cache_info().currsize == text._MAX_WORD_LISTS == 10
