"""Characterization of translatebot/text.py (cleanup task 6, area TX). Written before any cleanup edit."""
import pytest

from translatebot import text
from translatebot.config import cfg
from translatebot.text import (
    SHORTHAND_WORDS, _channel_is_watched, _chunk_lines, _clean_for_detection, _emoji_key, _is_shorthand,
    _normalize_language_arg, _parse_duration, _parse_message_link, _truncate, detect_foreign_language,
)


class Chan:
    def __init__(self, id=None, parent_id=None):
        if id is not None:
            self.id = id
        if parent_id is not None:
            self.parent_id = parent_id


def test_clean_for_detection_strips_noise_and_collapses_space():
    raw = "see https://example.com/a?b=1 and www.foo.org <@123> <#456> <@!7> <@&8> <:smile:9> <a:wave:10> `x = 1`\n\n```py\ncode\n```  end"
    assert _clean_for_detection(raw) == "see and end"
    assert _clean_for_detection("") == ""
    assert _clean_for_detection("  a \t b\n c ") == "a b c"
    assert _clean_for_detection("`unclosed") == "`unclosed"
    assert _clean_for_detection("<@abc> <:x:y>") == "<@abc> <:x:y>"


@pytest.mark.parametrize("cleaned, expected", [
    ("", True),
    ("gg wp ez", True),
    ("GG", True),
    ("lol that was great", False),         # 1 of 4 known
    ("gg wp that was nice", False),        # 3 of 5 known (nice counts): 0.6 < 0.75
    ("gg wp ez hello", True),              # 3 of 4 is exactly 0.75
    ("12345", False),                      # words exist, none known
    ("!!!", True),                         # no word characters at all
    ("don't", False),
    ("k", True),
])
def test_is_shorthand(cleaned, expected):
    assert _is_shorthand(cleaned) is expected


def test_shorthand_words_content():
    assert len(SHORTHAND_WORDS) == 53
    assert {"gg", "lol", "ping", "re", "dc", "ok", "yes", "no"} <= SHORTHAND_WORDS


@pytest.mark.parametrize("message, expected", [
    ("hello there, how is everyone doing today?", None),
    ("bonjour tout le monde, comment allez-vous aujourd'hui ?", "fr"),
    ("こんにちは、今日はみんな元気ですか？", "ja"),
    ("hola amigos, vamos a jugar esta noche", "es"),
    ("Ich habe keine Ahnung, was hier los ist, ehrlich gesagt.", "de"),
    ("wkwk iya bang nanti malam kita main bareng ya", "tl"),   # Indonesian chat, detected as Tagalog (see split notes)
    ("gg wp ez", None),
    ("lol", None),
    ("", None),
    ("1234 5678 9012", None),              # no letters
    ("short", None),                       # under MIN_TEXT_LENGTH (8)
    ("https://example.com/long/enough/to/pass/the/length", None),
    ("bonjour <@123> `code`", None),       # 'bonjour' is 7 characters once noise is removed
])
def test_detect_foreign_language(message, expected):
    assert detect_foreign_language(message, cfg) == expected


def test_detect_foreign_language_respects_settings(monkeypatch):
    french = "bonjour tout le monde, comment allez-vous aujourd'hui ?"
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "fr")
    assert detect_foreign_language(french, cfg) is None
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "fr-ca")  # compared by base language
    assert detect_foreign_language(french, cfg) is None
    monkeypatch.setattr(cfg, "TARGET_LANGUAGE", "en")
    monkeypatch.setattr(cfg, "LANGDETECT_CONFIDENCE_THRESHOLD", 1.0)
    assert detect_foreign_language(french, cfg) is None  # probability below 1.0
    monkeypatch.setattr(cfg, "LANGDETECT_CONFIDENCE_THRESHOLD", 0.6)
    monkeypatch.setattr(cfg, "MIN_TEXT_LENGTH", 1000)
    assert detect_foreign_language(french, cfg) is None
    monkeypatch.setattr(cfg, "MIN_TEXT_LENGTH", 1)
    assert detect_foreign_language(french, cfg) == "fr"


def test_detect_foreign_language_returns_none_when_detector_fails(monkeypatch):
    from langdetect import LangDetectException

    def boom(_text):
        raise LangDetectException(0, "no features")

    monkeypatch.setattr(text, "detect_langs", boom)
    assert detect_foreign_language("a perfectly long enough message", cfg) is None
    monkeypatch.setattr(text, "detect_langs", lambda _t: [])
    assert detect_foreign_language("a perfectly long enough message", cfg) is None


def test_channel_is_watched(monkeypatch):
    assert _channel_is_watched(Chan(5)) and _channel_is_watched(object())  # nothing configured: everything
    monkeypatch.setattr(text, "WATCHED_CHANNEL_IDS", {10, 20})
    assert _channel_is_watched(Chan(10))
    assert _channel_is_watched(Chan(99, parent_id=20))  # a thread of a watched channel
    assert not _channel_is_watched(Chan(99, parent_id=98))
    assert not _channel_is_watched(Chan(99))
    assert not _channel_is_watched(object())
    assert not _channel_is_watched(None)


@pytest.mark.parametrize("emoji, expected", [
    ("🌐", "🌐"), ("<:x:123>", "custom:123"), ("<a:y:456>", "custom:456"), ("❤️", "❤"), ("❤", "❤"), ("", ""),
    (" <:x:1>", " <:x:1>"),
])
def test_emoji_key(emoji, expected):
    assert _emoji_key(emoji) == expected


@pytest.mark.parametrize("raw, expected", [
    ("30m", 1800), ("2h", 7200), ("7d", 604800), ("10s", 10), (" 3H ", 10800), ("007s", 7), ("365d", 31536000),
    ("0m", None), ("0s", None), ("000d", None), ("366d", None), ("8761h", None), ("31536001s", None),
    ("9" * 400 + "d", None), ("9" * 5000 + "d", None), ("0" * 5000 + "5s", 5),
    ("", None), ("5", None), ("1w", None), ("m", None), ("1.5h", None), ("-5m", None), ("5 m", None), ("1h30m", None),
])
def test_parse_duration(raw, expected):
    result = _parse_duration(raw)
    assert result == expected
    if expected is not None:
        assert isinstance(result, int)


@pytest.mark.parametrize("raw, expected", [
    ("https://discord.com/channels/111/3001/555", (3001, 555)),
    ("555", (None, 555)),
    (" 777 ", (None, 777)),
    ("https://discord.com/channels/@me/3001/555", (3001, 555)),
    ("https://discord.com/channels/111/3001/555/", None),
    ("nonsense", None),
    ("", None),
    ("channels/1/2/3", (2, 3)),
    ("abc123", (None, 123)),             # any trailing digits count
    ("12/34", (None, 34)),               # the optional channel part needs the 'channels/<x>/' prefix
])
def test_parse_message_link(raw, expected):
    assert _parse_message_link(raw) == expected


@pytest.mark.parametrize("max_chars, expected", [
    (-1, ""), (0, ""), (2, "ab"), (3, "abc"), (4, "a..."), (9, "abcdef..."), (10, "abcdefghij"), (11, "abcdefghij"),
])
def test_truncate(max_chars, expected):
    assert _truncate("abcdefghij", max_chars) == expected


def test_truncate_short_text_is_returned_as_is():
    assert _truncate("", 0) == ""
    assert _truncate("abc", 5) == "abc"
    assert _truncate("abcdef", 3) == "abc"          # budget of 3 or less: no ellipsis
    assert _truncate("abcdef", 5) == "ab..."


def test_normalize_language_arg():
    assert _normalize_language_arg(None) == ("", None)
    assert _normalize_language_arg("") == ("", None)
    assert _normalize_language_arg("  Brazilian   Portuguese ") == ("brazilian portuguese", None)
    assert _normalize_language_arg("x" * 30) == ("x" * 30, None)
    cleaned, error = _normalize_language_arg("X" * 31)
    assert cleaned == "x" * 31
    assert error == "❌ `language` must be 30 characters or fewer."


def test_chunk_lines():
    assert _chunk_lines([]) == []
    assert _chunk_lines(["a", "b", "c"]) == ["a\nb\nc"]
    # each line counts len + 1; a chunk closes when the next line would push it past the limit
    assert _chunk_lines(["a" * 30, "b" * 30, "c" * 50, "d"], 64) == ["a" * 30 + "\n" + "b" * 30, "c" * 50 + "\nd"]
    assert _chunk_lines(["aaaa", "bb"], 5) == ["aaaa", "bb"]
    assert _chunk_lines(["aaa", "b"], 5) == ["aaa", "b"]      # 3+1 + 1+1 = 6 > 5
    assert _chunk_lines(["aaa", "b"], 6) == ["aaa\nb"]


def test_chunk_lines_boundary_and_oversize_lines():
    # length is len(line)+1 per line, so two lines of 2 fit exactly into a limit of 6 but not 5
    assert _chunk_lines(["aa", "bb"], 6) == ["aa\nbb"]
    assert _chunk_lines(["aa", "bb"], 5) == ["aa", "bb"]
    # a single line longer than the limit is never split
    assert _chunk_lines(["x" * 10], 4) == ["x" * 10]
    assert _chunk_lines(["", ""], 1) == ["", ""]
    assert _chunk_lines(["a", "b"]) == ["a\nb"]  # default limit 4000
