"""Text helpers: URL and mention patterns, foreign-language detection, durations and truncation."""

import re
import unicodedata
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from lingua import LanguageDetector, LanguageDetectorBuilder
from wordfreq import available_languages, cB_to_zipf, read_cBpack

from translatebot.config import (
    MAX_LANGUAGE_CHARS, MAX_MUTE_SECONDS, _CUSTOM_EMOJI_RE, GuildSettings, lingua_languages, normalize_language,
)


# What language detection ignores: links, user/channel/role mentions, custom emoji and code.
_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_MENTION_RE = re.compile(r"<[@#]!?&?(\d+)>")
_INLINE_EMOJI_RE = re.compile(r"<a?:\w+:\d+>")
_CODE_RE = re.compile(r"```[\s\S]*?```|`[^`]+`")
# Discord timestamps (<t:1700000000:R>) and slash-command mentions (</ask:123>, </autotranslate list:123>).
_TIMESTAMP_RE = re.compile(r"<t:-?\d+(?::[tTdDfFR])?>")
_COMMAND_MENTION_RE = re.compile(r"</[\w -]+:\d+>")
# The whole input is a message link ".../channels/<guild>/<channel>/<message>" (groups 1 and 2), with an optional
# ?query or #fragment, or a bare message ID (group 3).
_MESSAGE_LINK_RE = re.compile(r"\S*channels/[^/\s]+/(\d+)/(\d+)(?:[?#]\S*)?|(\d+)")

# Han (CJK ideographs), Hiragana, Katakana (without the "・" and "ー" marks) and Hangul syllables: one such character
# carries about as much as a short word, so text with at least _CJK_MIN_CHARACTERS of them is detected whatever its
# length (MIN_TEXT_LENGTH counts characters). Hangul jamo ("ㅋㅋㅋ") and halfwidth kana don't count, and neither does a
# single character ("草"): such reactions stay subject to MIN_TEXT_LENGTH.
_CJK_RE = re.compile(
    "[\u3040-\u309f\u30a0-\u30fa\u30fd-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7a3"
    "\uf900-\ufaff\U00020000-\U0003134f]")
_CJK_MIN_CHARACTERS = 2

# Chat shorthand that is never worth translating; a message made up of these (see _is_shorthand) is skipped.
SHORTHAND_WORDS = {
    "gg", "wp", "ez", "afk", "lol", "lmao", "wtf", "ty", "thx", "np", "gl", "xd",
    "hf", "brb", "gtg", "ggwp", "mb", "ns", "tyvm", "tyty", "pls", "plz",
    "ok", "k", "yes", "no", "nice", "rip", "omg", "omw", "idk", "imo", "imho",
    "btw", "asap", "fyi", "irl", "rn", "smh", "tbh", "tbf", "wyd", "wbu",
    "cya", "gn", "gm", "ga", "n1", "nt", "rq", "re", "dc", "ping",
}


def _clean_for_detection(text: str) -> str:
    """`text` without links, mentions, custom emoji, timestamps, command mentions and code, whitespace collapsed to single
    spaces."""
    for pattern in (_URL_RE, _MENTION_RE, _INLINE_EMOJI_RE, _TIMESTAMP_RE, _COMMAND_MENTION_RE, _CODE_RE):
        text = pattern.sub(" ", text)
    return " ".join(text.split())


def _is_shorthand(cleaned: str) -> bool:
    """True when `cleaned` has no words, or at least 75% of them are in SHORTHAND_WORDS."""
    words = re.findall(r"\w+(?:'\w+)*", cleaned)
    known = sum(1 for word in words if word.lower() in SHORTHAND_WORDS)
    return not words or known >= max(1, len(words) * 0.75)


def _without_shorthand(cleaned: str) -> str:
    """`cleaned` without its SHORTHAND_WORDS (ignoring case and trailing . , ! ?), or unchanged if nothing else is left.
    Shorthand is English-looking in any language, so it would pull detection towards English."""
    kept = [word for word in cleaned.split() if word.lower().strip(".,!?") not in SHORTHAND_WORDS]
    return " ".join(kept) or cleaned


# The bot's one detector, once build_language_detector() has made it (a dict, so the module global is never rebound).
_DETECTOR: Dict[str, LanguageDetector] = {}


def build_language_detector() -> None:
    """Build the bot's one detector (every language lingua knows, high accuracy, models preloaded) unless it exists.
    It blocks while the models load, so the bot calls it once off the event loop before login (TranslateBot.setup_hook)."""
    if "detector" not in _DETECTOR:
        _DETECTOR["detector"] = LanguageDetectorBuilder.from_all_languages().with_preloaded_language_models().build()


def _language_detector() -> Optional[LanguageDetector]:
    """The detector, or None until build_language_detector() has run."""
    return _DETECTOR.get("detector")


# wordfreq's list for a lingua language, where its code differs: Filipino for Tagalog, one list for both Norwegians, and
# one (in Latin script, so not for lingua's Serbian, which is Cyrillic) for Bosnian and Croatian. Chinese, Japanese and
# Korean have none here: they don't separate words with spaces, and their script already tells them apart.
_WORD_LIST_CODES = {"tl": "fil", "nn": "nb", "bs": "sh", "hr": "sh"}
_NO_WORD_LIST = frozenset({"zh", "ja", "ko"})
# How many word lists stay loaded (about 4 MB each); the least recently used one goes first.
_MAX_WORD_LISTS = 10
# With no list for the detected language, a text reads as the target language when at least this share of its words are
# common words of the target.
_MIN_KNOWN_SHARE = 0.5
_STRETCHED_RE = re.compile(r"(.)\1{2,}")


@lru_cache(maxsize=_MAX_WORD_LISTS)
def _word_list(code: str) -> Optional[Dict[str, float]]:
    """The common words of lingua's language `code` (ISO 639-1), each with how common it is on the Zipf scale (3 to 8,
    one more = ten times as common), or None when there is no list for it."""
    path = available_languages("small").get(_WORD_LIST_CODES.get(code, code))
    if path is None or code in _NO_WORD_LIST:
        return None
    return {word: cB_to_zipf(-centibels) for centibels, words in enumerate(read_cBpack(path)) for word in words}


def _words(text: str) -> List[str]:
    """The lowercase words of `text`: runs of letters (with their combining marks) and inner apostrophes."""
    text = unicodedata.normalize("NFC", text.lower()).replace("\u2019", "'")
    spaced = "".join(ch if ch.isalpha() or ch == "'" or unicodedata.category(ch)[0] == "M" else " " for ch in text)
    return [word for word in (part.strip("'") for part in spaced.split()) if any(ch.isalpha() for ch in word)]


def _word_frequency(word: str, words: Dict[str, float]) -> float:
    """How common `word` is in a _word_list, 0 when it isn't in it. A letter stretched to three or more also counts as
    one or two of it ("sooo", "goood"); an unlisted word with apostrophes ("c'est") is as common as its rarest part."""
    found = max(words.get(form, 0.0) for form in (word, _STRETCHED_RE.sub(r"\1", word), _STRETCHED_RE.sub(r"\1\1", word)))
    if not found and "'" in word:
        found = min(words.get(part, 0.0) for part in word.split("'") if part)
    return found


def _reads_as_target(text: str, detected: str, target: str, margin: float) -> bool:
    """True when the words of `text`, which lingua took for the language `detected`, say it is in `target` after all
    (both are lingua's ISO 639-1 codes). Lingua goes by letter patterns, so typos, slang and names mislead it.

    The words' average frequency in the target must be at least `margin` (DETECTION_WORD_MARGIN, powers of ten) above that
    in the detected language, or without a list for that one, _MIN_KNOWN_SHARE of them must be known in the target.
    False (lingua's word stands) when the target has no list or knows none of the words."""
    target_list, detected_list = _word_list(target), _word_list(detected)
    words = _words(text)
    in_target = [_word_frequency(word, target_list) for word in words] if target_list else []
    if not any(in_target):
        return False
    if detected_list is None:
        return sum(1 for frequency in in_target if frequency) >= _MIN_KNOWN_SHARE * len(words)
    in_detected = [_word_frequency(word, detected_list) for word in words]
    return (sum(in_target) - sum(in_detected)) / len(words) >= margin


def detect_foreign_language(text: str, settings: GuildSettings) -> Optional[str]:
    """The detected language code if `text` isn't in the server's target language, else None.

    `settings` (the server's snapshot) gives TARGET_LANGUAGE, MIN_TEXT_LENGTH and DETECTION_WORD_MARGIN.
    Skipped (None): everything until build_language_detector() has run; text shorter than MIN_TEXT_LENGTH once links,
    mentions, emoji and code are removed (unless it has 2 or more Chinese, Japanese or Korean characters, see
    _CJK_RE), text without letters, and shorthand. Otherwise the text, with its shorthand words removed, is foreign
    when lingua's likeliest language isn't the target, unless its words read as the target (_reads_as_target; not asked
    when lingua rules the target out, e.g. by its script). The code is normalised like a model's labels ("zh" -> "zh-cn",
    Bokmal -> "no"); "unknown" when lingua recognises no language at all. A target lingua can't detect ("kn", "ml",
    "ne") is never confirmed, so for it every text that passes the filters is foreign."""
    detector = _language_detector()
    if detector is None:  # not built yet: never load models here, on the event loop
        return None
    cleaned = _clean_for_detection(text)
    if len(cleaned) < settings.MIN_TEXT_LENGTH and len(_CJK_RE.findall(cleaned)) < _CJK_MIN_CHARACTERS:
        return None
    if not any(ch.isalpha() for ch in cleaned) or _is_shorthand(cleaned):
        return None
    sample = _without_shorthand(cleaned)
    confidences = detector.compute_language_confidence_values(sample)
    top = confidences[0].language if confidences and confidences[0].value > 0 else None
    target = lingua_languages(settings.TARGET_LANGUAGE)
    if top is None:
        return "unknown"
    if top in target:
        return None
    detected = top.iso_code_639_1.name.lower()
    possible = [value.language.iso_code_639_1.name.lower() for value in confidences
                if value.language in target and value.value > 0]
    # Several possible targets are the two Norwegians, which share one word list.
    if possible and _reads_as_target(sample, detected, possible[0], settings.DETECTION_WORD_MARGIN):
        return None
    return normalize_language(detected)


def _emoji_key(emoji: str) -> str:
    """A key that compares emoji by identity: 'custom:<id>' for custom emoji, else the emoji without its
    variation selector (so a reaction with and without U+FE0F match)."""
    match = _CUSTOM_EMOJI_RE.match(emoji)
    return f"custom:{match.group(1)}" if match else emoji.replace("\ufe0f", "")


_SECONDS_PER_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400}


_DURATION_RE = re.compile(r"(\d+)([smhd])")


def _is_duration_shape(raw: str) -> bool:
    """True when `raw` is a whole number and one unit ('30s', '5m', '2h', '7d'), whatever its size."""
    return _DURATION_RE.fullmatch(raw.strip().lower()) is not None


def _parse_duration(raw: str) -> Optional[int]:
    """Seconds for '30s', '5m', '2h' or '7d' (a whole number and one unit), else None.

    None also means out of range: the result must be more than 0 and at most MAX_MUTE_SECONDS. Use
    `_is_duration_shape` to tell a malformed value from an out-of-range one.
    """
    match = _DURATION_RE.fullmatch(raw.strip().lower())
    if not match:
        return None
    digits = match.group(1).lstrip("0")
    # Longer than any allowed value in seconds: refuse without int(), which rejects more than 4300 digits.
    if len(digits) > len(str(MAX_MUTE_SECONDS)):
        return None
    seconds = int(digits or "0") * _SECONDS_PER_UNIT[match.group(2)]
    return seconds if 0 < seconds <= MAX_MUTE_SECONDS else None


def _parse_message_link(link: str) -> Optional[Tuple[Optional[int], int]]:
    """(channel_id or None, message_id) from a message link or a bare message ID."""
    link = link.strip()
    if link.startswith("<") and link.endswith(">"):  # Discord's way of posting a link without a preview
        link = link[1:-1]
    match = _MESSAGE_LINK_RE.fullmatch(link)
    if not match:
        return None
    channel_id, message_id, bare_id = match.groups()
    if bare_id:
        return None, int(bare_id)
    return int(channel_id), int(message_id)


def _truncate(text: str, max_chars: int) -> str:
    """`text` cut to at most `max_chars` characters, ending in '...' when there is room for it."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max(0, max_chars)]
    return text[: max_chars - 3] + "..."


def _normalize_language_arg(raw: Optional[str]) -> Tuple[str, Optional[str]]:
    """(lowercased `raw` with whitespace collapsed, an error message or None) for a `language` command option."""
    cleaned = " ".join((raw or "").split()).lower()
    if len(cleaned) > MAX_LANGUAGE_CHARS:
        return cleaned, f"❌ `language` must be {MAX_LANGUAGE_CHARS} characters or fewer."
    return cleaned, None


def _chunk_lines(lines: Sequence[str], limit: int = 4000) -> List[str]:
    """Join `lines` with newlines into chunks of at most `limit` characters (a line counts its newline).

    A single line longer than `limit` is not split; it becomes a chunk of its own."""
    chunks: List[str] = []
    current: List[str] = []
    length = 0
    for line in lines:
        if current and length + len(line) + 1 > limit:
            chunks.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks
