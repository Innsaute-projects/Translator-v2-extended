"""W3-D1: detection by lingua (all languages): foreign when the likeliest language isn't the target AND the confidence in
the target is below DETECTION_TARGET_CONFIDENCE; shorthand words are removed first. Orchestrator answers of 2026-12-18
(task 38): "no" is Bokmal and Nynorsk together (Q1); kn, ml and ne stay valid targets and everything is foreign there
(Q2); text with letters and no detectable language is foreign as "unknown" (Q3); TARGET_LANGUAGE_CODES (Q4)."""
import pytest
from lingua import Language

from translatebot import config
from translatebot.config import cfg, lingua_languages
from translatebot.text import _without_shorthand, detect_foreign_language

NORWEGIAN = "Eg veit ikkje kva som skjer her, ærleg talt"  # Nynorsk
KANNADA = "ನಾನು ನಾಳೆ ಬರುತ್ತೇನೆ"


def test_a_likely_target_language_is_not_foreign(monkeypatch):
    # "oh my god way" (shorthand "no" removed): Welsh is likeliest, but English is at 0.058
    assert detect_foreign_language("oh my god no way", cfg) is None
    monkeypatch.setattr(cfg, "DETECTION_TARGET_CONFIDENCE", 0.1)
    assert detect_foreign_language("oh my god no way", cfg) == "cy"


def test_shorthand_words_are_removed_before_detecting():
    assert _without_shorthand("lol that was great, gg!") == "that was great,"
    assert _without_shorthand("gg wp") == "gg wp"  # nothing else left: kept


def test_norwegian_target_covers_bokmal_and_nynorsk(monkeypatch):
    assert lingua_languages("no") == lingua_languages("nb") == {Language.BOKMAL, Language.NYNORSK}
    assert detect_foreign_language(NORWEGIAN, cfg) == "no"
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "no")
    assert detect_foreign_language(NORWEGIAN, cfg) is None


@pytest.mark.parametrize("target", ["kn", "ml", "ne"])
def test_a_target_lingua_lacks_makes_everything_foreign(monkeypatch, target):
    assert lingua_languages(target) == frozenset()
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", target)
    assert detect_foreign_language("hello there, how is everyone doing today?", cfg) == "en"


def test_text_in_no_detectable_language_is_foreign_as_unknown():
    assert detect_foreign_language(KANNADA, cfg) == "unknown"


def test_target_language_codes_keep_the_old_ones_and_add_linguas():
    parse = config.SETTINGS["TARGET_LANGUAGE"].parse
    for code in ("en", "zh", "zh-cn", "zh-tw", "no", "kn", "ml", "ne", "eo", "la", "ms", "nb", "nn"):
        assert parse(code) == code
    with pytest.raises(ValueError):
        parse("xx")
    assert not hasattr(config, "LANGDETECT_CODES")
