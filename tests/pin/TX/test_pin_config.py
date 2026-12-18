"""Characterization of translatebot/config.py parsers and loaders (cleanup task 6, area TX).

These tests describe what the code does today, odd results included. They were written before any cleanup edit.
"""
import re

import pytest

from translatebot import config
from translatebot.config import (
    SETTINGS, _base_language, _choice, _flag, _force_emoji, _language_code, _number, _optional_id,
    _personality, config_problems, cfg, display_value, load_config, same_language,
)


def _error(parse, raw):
    with pytest.raises(ValueError) as info:
        parse(raw)
    return str(info.value)


def test_base_language_and_same_language():
    assert _base_language(" ZH-CN ") == "zh"
    assert _base_language("") == ""
    assert same_language("zh", "zh-cn") and same_language("ZH-TW", " zh-cn")
    assert not same_language("en", "fr")
    assert same_language("", "")


@pytest.mark.parametrize("raw, expected", [
    ("en", "en"), (" FR ", "fr"), ("zh-cn", "zh-cn"), ("zh", "zh"),
])
def test_language_code_accepts(raw, expected):
    assert _language_code(raw) == expected


# Only a profile name ("zh-cn") or a bare base ("zh") passes: "fr-ca" and "pt-br" are refused.
@pytest.mark.parametrize("raw", ["", "xx", "english", "zz-cn", "fr-CA", "pt-br"])
def test_language_code_rejects(raw):
    assert _error(_language_code, raw) == "must be a language code like 'en', 'fr', 'ja' or 'zh-cn'"


def test_number_int_float_parsing():
    assert _number(int)(" 5 ") == 5
    assert _number(float)("1.5") == 1.5
    assert _error(_number(int), "1.5") == "must be a whole number"
    assert _error(_number(float), "abc") == "must be a number"
    assert _error(_number(int), "") == "must be a whole number"


def test_number_positive_and_bounds():
    positive = _number(float, positive=True)
    assert positive("0.1") == 0.1
    assert _error(positive, "0") == "must be greater than 0"
    assert _error(positive, "-2") == "must be greater than 0"
    at_least = _number(int, 1)
    assert at_least("1") == 1
    assert _error(at_least, "0") == "must be 1 or greater"
    assert _error(_number(float, 0), "-0.5") == "must be 0 or greater"
    between = _number(float, 0.0, 1.0)
    assert between("0") == 0.0 and between("1") == 1.0
    assert _error(between, "1.5") == "must be between 0.0 and 1.0"
    assert _error(between, "-0.1") == "must be between 0.0 and 1.0"


def test_number_nan_and_inf():
    # BH-TX-2: every number parser refuses nan and inf as not finite (a bounded range already did, with its range text).
    assert _error(_number(float, 0.0, 1.0), "nan") == "must be a finite number"
    assert _error(_number(float, 0), "nan") == "must be a finite number"
    assert _error(_number(float, positive=True), "inf") == "must be a finite number"
    assert _error(_number(float, positive=True), "nan") == "must be a finite number"
    assert _error(_number(float, 0.0, 1.0), "inf") == "must be a finite number"


def test_choice():
    parse = _choice("low", "medium", "high")
    assert parse(" HIGH ") == "high"
    assert _error(parse, "x") == "must be 'low' or 'medium' or 'high'"
    assert _error(_choice("a"), "") == "must be 'a'"


@pytest.mark.parametrize("raw, expected", [
    ("1", True), ("true", True), (" YES ", True), ("on", True), ("True", True),
    ("0", False), ("false", False), ("no", False), ("off", False), (" OFF ", False),
])
def test_flag(raw, expected):
    assert _flag(raw) is expected


@pytest.mark.parametrize("raw", ["", "  ", "ture", "enabled", "y", "2"])
def test_flag_rejects_everything_else(raw):
    # CL-TX-3 (approved, decisions.md:20): a typo used to read as False without any error.
    assert _error(_flag, raw) == "must be 'true' or 'false'"


@pytest.mark.parametrize("raw, expected", [
    ("123", 123), (" 42 ", 42), ("", None), ("0", None), ("none", None), ("OFF", None), ("disabled", None),
    ("False", None), ("007", 7),
])
def test_optional_id(raw, expected):
    assert _optional_id(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "-5", "1.5", "12 34"])
def test_optional_id_rejects(raw):
    assert _error(_optional_id, raw) == "must be a numeric ID"


def test_personality():
    assert _personality("  sarcastic   pirate ") == "sarcastic pirate"
    for reset in ["", "NONE", "off", "Neutral", "default", "  "]:
        assert _personality(reset) == ""
    assert _personality("x" * 250) == "x" * 250
    assert _error(_personality, "x" * 251) == "must be 250 characters or fewer"
    assert _personality("none of the above") == "none of the above"


def test_force_emoji():
    assert _force_emoji(" 🌐 ") == "🌐"
    assert _force_emoji("❤️") == "❤️"
    assert _force_emoji("<:name:123>") == "<:name:123>"
    assert _force_emoji("<a:dance:99>") == "<a:dance:99>"
    for off in ["", "none", "OFF", "disabled", "false", "  "]:
        assert _force_emoji(off) == ""
    message = "must be a single emoji (unicode or custom like <:name:id>), or 'off' to disable"
    for bad in ["a", "abc", "1", "two words", "🌐 🌐", "x" * 17, "<:bad name:1>"]:
        assert _error(_force_emoji, bad) == message
    assert _force_emoji("<:name:abc>") == "<:name:abc>"  # not a valid custom emoji, yet accepted: it has punctuation
    assert _force_emoji("é") == "é"  # a non-ASCII letter passes: only ASCII alphanumerics are refused
    assert _force_emoji("🌐" * 16) == "🌐" * 16


def test_settings_table_shape():
    assert list(SETTINGS) == [
        "TARGET_LANGUAGE", "BATCH_WINDOW_SECONDS", "MAX_BATCH_AGE_SECONDS", "API_CALL_INTERVAL_SECONDS",
        "ASK_DAILY_LIMIT", "OUTPUT_MODE", "TRANSLATIONS_CHANNEL_ID", "MAX_CONTEXT_TOKENS",
        "DETECTION_TARGET_CONFIDENCE", "MIN_TEXT_LENGTH", "MAX_CONTEXT_MESSAGES",
        "TRANSLATION_NOTE_PERSONALITY", "ENABLE_REASONING", "REASONING_EFFORT", "LOG_CHANNEL_ID",
        "FORCE_TRANSLATE_EMOJI",
    ]
    defaults = {key: setting.default for key, setting in SETTINGS.items()}
    assert defaults == {
        "TARGET_LANGUAGE": "en", "BATCH_WINDOW_SECONDS": "5", "MAX_BATCH_AGE_SECONDS": "30",
        "API_CALL_INTERVAL_SECONDS": "5.0", "ASK_DAILY_LIMIT": "20", "OUTPUT_MODE": "same_channel",
        "TRANSLATIONS_CHANNEL_ID": "", "MAX_CONTEXT_TOKENS": "5000", "DETECTION_TARGET_CONFIDENCE": "0.05",
        "MIN_TEXT_LENGTH": "8", "MAX_CONTEXT_MESSAGES": "5", "TRANSLATION_NOTE_PERSONALITY": "",
        "ENABLE_REASONING": "true", "REASONING_EFFORT": "low", "LOG_CHANNEL_ID": "", "FORCE_TRANSLATE_EMOJI": "🌐",
    }
    assert {k for k, s in SETTINGS.items() if s.scope == "global"} == {  # owner only (task 28: scope replaces owner_only)
        "API_CALL_INTERVAL_SECONDS", "ASK_DAILY_LIMIT", "MAX_CONTEXT_TOKENS", "ENABLE_REASONING", "REASONING_EFFORT"}
    assert {k for k, s in SETTINGS.items() if s.invalidates_cache} == {"TARGET_LANGUAGE", "TRANSLATION_NOTE_PERSONALITY"}
    assert {k for k, s in SETTINGS.items() if not s.blank_means_default} == {"FORCE_TRANSLATE_EMOJI"}
    for key, setting in SETTINGS.items():
        assert setting.key == key
        setting.parse(setting.default)  # every default is itself valid


def test_setting_is_frozen():
    with pytest.raises(Exception):
        SETTINGS["TARGET_LANGUAGE"].default = "fr"


def test_config_problems(monkeypatch):
    assert config_problems(cfg) == []
    monkeypatch.setattr(cfg, "MAX_BATCH_AGE_SECONDS", 1.0)
    monkeypatch.setattr(cfg, "BATCH_WINDOW_SECONDS", 2.0)
    monkeypatch.setattr(cfg, "OUTPUT_MODE", "dedicated_channel")
    monkeypatch.setattr(cfg, "TRANSLATIONS_CHANNEL_ID", None)
    assert config_problems(cfg) == [
        "MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS",
        "TRANSLATIONS_CHANNEL_ID is required when OUTPUT_MODE=dedicated_channel",
    ]
    monkeypatch.setattr(cfg, "MAX_BATCH_AGE_SECONDS", 2.0)  # equal is allowed
    monkeypatch.setattr(cfg, "TRANSLATIONS_CHANNEL_ID", 5)
    assert config_problems(cfg) == []


def test_load_config_fixture_values():
    assert load_config() == []
    assert cfg.TARGET_LANGUAGE == "en"
    assert cfg.BATCH_WINDOW_SECONDS == 5.0
    assert cfg.API_CALL_INTERVAL_SECONDS == 5.0
    assert cfg.ASK_DAILY_LIMIT == 20 and isinstance(cfg.ASK_DAILY_LIMIT, int)
    assert cfg.TRANSLATIONS_CHANNEL_ID is None and cfg.LOG_CHANNEL_ID is None
    assert cfg.ENABLE_REASONING is True
    assert cfg.FORCE_TRANSLATE_EMOJI == "🌐"
    assert set(vars(cfg)) == set(SETTINGS)


def test_load_config_collects_every_error_in_order(monkeypatch):
    monkeypatch.setenv("TARGET_LANGUAGE", "xx")
    monkeypatch.setenv("MIN_TEXT_LENGTH", "0")
    monkeypatch.setattr(config, "TOKEN", "")
    monkeypatch.setattr(config, "MASTER_PASSWORD", "")
    monkeypatch.setattr(config, "OWNER_USER_ID", 0)
    assert load_config() == [
        "TARGET_LANGUAGE must be a language code like 'en', 'fr', 'ja' or 'zh-cn'",
        "MIN_TEXT_LENGTH must be 1 or greater",
        "DISCORD_BOT_TOKEN is missing",
        "MASTER_PASSWORD is missing",
        "OWNER_USER_ID is missing",
    ]
    # A setting that fails to parse keeps the value it had before.
    assert cfg.TARGET_LANGUAGE == "en" and cfg.MIN_TEXT_LENGTH == 8


def test_load_config_returns_cross_setting_problems_only_when_no_errors(monkeypatch):
    monkeypatch.setenv("BATCH_WINDOW_SECONDS", "10")
    monkeypatch.setenv("MAX_BATCH_AGE_SECONDS", "5")
    assert load_config() == ["MAX_BATCH_AGE_SECONDS must be >= BATCH_WINDOW_SECONDS"]
    monkeypatch.setenv("TARGET_LANGUAGE", "xx")
    errors = load_config()
    assert len(errors) == 1 and errors[0].startswith("TARGET_LANGUAGE")


def test_load_config_blank_flag_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("ENABLE_REASONING", "")
    assert load_config() == []
    assert cfg.ENABLE_REASONING is True
    monkeypatch.setenv("ENABLE_REASONING", "ture")
    assert load_config() == ["ENABLE_REASONING must be 'true' or 'false'"]


def test_load_config_blank_values(monkeypatch):
    monkeypatch.setenv("MIN_TEXT_LENGTH", "  ")  # blank means the default for most settings
    monkeypatch.setenv("FORCE_TRANSLATE_EMOJI", "")  # ... but blank turns the emoji off
    assert load_config() == []
    assert cfg.MIN_TEXT_LENGTH == 8
    assert cfg.FORCE_TRANSLATE_EMOJI == ""


def test_load_config_reads_environment_at_call_time(monkeypatch):
    monkeypatch.setenv("ENABLE_REASONING", "off")
    monkeypatch.setenv("TRANSLATIONS_CHANNEL_ID", "555")
    monkeypatch.setenv("TRANSLATION_NOTE_PERSONALITY", "  dry   wit ")
    assert load_config() == []
    assert cfg.ENABLE_REASONING is False and cfg.TRANSLATIONS_CHANNEL_ID == 555
    assert cfg.TRANSLATION_NOTE_PERSONALITY == "dry wit"


def test_display_value_of_the_global_settings():
    assert display_value(getattr(cfg, SETTINGS["TARGET_LANGUAGE"].key)) == "en"
    assert display_value(getattr(cfg, SETTINGS["TRANSLATIONS_CHANNEL_ID"].key)) == "(not set)"
    assert display_value(getattr(cfg, SETTINGS["TRANSLATION_NOTE_PERSONALITY"].key)) == "(not set)"
    assert display_value(getattr(cfg, SETTINGS["ENABLE_REASONING"].key)) == "True"
    assert display_value(getattr(cfg, SETTINGS["BATCH_WINDOW_SECONDS"].key)) == "5.0"


def test_display_value_treats_zero_and_false_as_values(monkeypatch):
    monkeypatch.setattr(cfg, "ASK_DAILY_LIMIT", 0)
    monkeypatch.setattr(cfg, "ENABLE_REASONING", False)
    assert display_value(getattr(cfg, SETTINGS["ASK_DAILY_LIMIT"].key)) == "0"
    assert display_value(getattr(cfg, SETTINGS["ENABLE_REASONING"].key)) == "False"


def test_module_constants():
    assert config.CHARS_PER_TOKEN == 4 and config.MAX_TRACKED_MESSAGES == 5000
    assert config.MAX_INPUT_CHARS == 4000 and config.MAX_LANGUAGE_CHARS == 30
    assert config.RANGE_MAX_MESSAGES == 50 and config.ASK_HISTORY_MAX_TURNS == 12
    assert config.ASK_MAX_CHANNEL_HISTORY == 50 and config.STATS_SAVE_INTERVAL == 60
    assert config.CACHE_MAX_ENTRIES == 20000 and config.CACHE_MAX_CHARS == 8000000  # A6
    assert config.RANGE_TRANSLATE_COOLDOWN == 60.0 and config.PASSWORD_ATTEMPT_COOLDOWN == 10.0
    assert config.RANGE_QUEUE_MAX == 3
    assert config.WATCHED_CHANNEL_IDS == set() and config.IGNORED_USER_IDS == set()
    assert re.fullmatch(config._CUSTOM_EMOJI_RE.pattern, "<:a_b:12>")
    assert config.DATA_DIR.name  # redirected by TRANSLATOR_DATA_DIR in tests


def test_id_set(monkeypatch):
    monkeypatch.setenv("SOME_IDS", "1, 2,,3 ,")
    assert config._id_set("SOME_IDS") == {1, 2, 3}
    assert config._id_set("MISSING_IDS_VAR") == set()
    # BH-TX-5: a bad entry no longer raises; the good ones are kept and the problem is recorded (see tests/regress)
    monkeypatch.setattr(config, "_ENV_PROBLEMS", {})
    monkeypatch.setenv("SOME_IDS", "1,x")
    assert config._id_set("SOME_IDS") == {1}


def test_unused_text_parser_is_gone():
    # CL-TX-1 (approved): config._text was never used by any setting.
    assert not hasattr(config, "_text")
