"""W4-D1, D5 and D6 (tasks 46, 47): lingua's confidence and the words' frequencies are weighed in one score, to which
DETECTION_SENSITIVITY is added; a text under MIN_TEXT_LENGTH is looked up in the word lists alone."""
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


def test_a_higher_sensitivity_translates_more_and_a_lower_one_less(monkeypatch):
    assert detect_foreign_language("chto ty delaesh segodnya", cfg) is None  # Russian in Latin letters
    monkeypatch.setattr(cfg, "DETECTION_SENSITIVITY", 3.0)
    assert detect_foreign_language("chto ty delaesh segodnya", cfg) is not None
    monkeypatch.setattr(cfg, "DETECTION_SENSITIVITY", -3.0)
    assert detect_foreign_language("on a encore perdu", cfg) is None


@pytest.mark.parametrize("message", ["yaar ye kya ho raha hai", "ano ba yan grabe"])
def test_foreign_text_is_caught_when_lingua_names_a_language_without_a_word_list(message):
    assert _word_list(next(iter(_confidences(message)))) is None  # the old word check then let these pass as English
    assert detect_foreign_language(message, cfg) is not None


def _confidences(message):
    values = text._language_detector().compute_language_confidence_values(message)
    return {value.language.iso_code_639_1.name.lower(): value.value for value in values}


def test_linguas_verdict_stands_without_word_evidence(monkeypatch):
    assert detect_foreign_language("ありがとう bro", cfg) == "ja"      # the script rules English out, whatever "bro" is
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "la")                # Latin has no word list
    assert detect_foreign_language("das war gut", cfg) == "de"


def test_the_score_works_for_another_target_language(monkeypatch):
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "fr")
    assert detect_foreign_language("il est trop fort ce mec", cfg) is None  # lingua says Esperanto
    assert detect_foreign_language("that was actually insane", cfg) == "en"


@pytest.mark.parametrize("message", ["jeg vet ikke hva du mener", "eg veit ikkje kva du meiner"])
def test_norwegian_is_not_compared_with_its_own_word_list(monkeypatch, message):
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "no")
    assert detect_foreign_language(message, cfg) is None


@pytest.mark.parametrize("message, expected", [("gracias", "es"), ("danke", "de"), ("grazie", "it"), ("salamat", "tl"),
                                               ("bonjour", "fr"), ("привет", "ru")])
def test_short_text_is_foreign_when_only_another_language_uses_its_words(message, expected):
    assert len(message) < cfg.MIN_TEXT_LENGTH
    assert detect_foreign_language(message, cfg) == expected


@pytest.mark.parametrize("message", ["lol", "haha", "bruh", "sheesh", "nah", "no", "Messi", "asdfgh", "123",
                                     "va bene", "hola"])
def test_other_short_text_is_left_alone(message):
    assert detect_foreign_language(message, cfg) is None


def test_short_text_is_left_alone_for_a_target_without_a_word_list(monkeypatch):
    for target in ("la", "ja", "kn"):
        monkeypatch.setattr(cfg, "TARGET_LANGUAGE", target)
        assert detect_foreign_language("hola", cfg) is None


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


def test_every_compared_language_has_a_word_list():
    assert all(_word_list(code) for code in text._COMPARED_LANGUAGES)
