"""Text helpers: URL and mention patterns, foreign-language detection, durations and truncation."""

import re
from typing import Any, List, Optional, Sequence, Tuple

from langdetect import LangDetectException, detect_langs

from translatebot.config import MAX_LANGUAGE_CHARS, MAX_MUTE_SECONDS, WATCHED_CHANNEL_IDS, _CUSTOM_EMOJI_RE, GuildSettings, same_language


# What language detection ignores: links, user/channel/role mentions, custom emoji and code.
_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_MENTION_RE = re.compile(r"<[@#]!?&?(\d+)>")
_INLINE_EMOJI_RE = re.compile(r"<a?:\w+:\d+>")
_CODE_RE = re.compile(r"```[\s\S]*?```|`[^`]+`")
# A message ID, optionally preceded by "channels/<guild>/<channel>/" (group 1 = channel, group 2 = message).
_MESSAGE_LINK_RE = re.compile(r"(?:channels/[^/]+/(\d+)/)?(\d+)$")

# Chat shorthand that is never worth translating; a message made up of these (see _is_shorthand) is skipped.
SHORTHAND_WORDS = {
    "gg", "wp", "ez", "afk", "lol", "lmao", "wtf", "ty", "thx", "np", "gl", "xd",
    "hf", "brb", "gtg", "ggwp", "mb", "ns", "tyvm", "tyty", "pls", "plz",
    "ok", "k", "yes", "no", "nice", "rip", "omg", "omw", "idk", "imo", "imho",
    "btw", "asap", "fyi", "irl", "rn", "smh", "tbh", "tbf", "wyd", "wbu",
    "cya", "gn", "gm", "ga", "n1", "nt", "rq", "re", "dc", "ping",
}


def _clean_for_detection(text: str) -> str:
    """`text` without links, mentions, custom emoji and code, whitespace collapsed to single spaces."""
    for pattern in (_URL_RE, _MENTION_RE, _INLINE_EMOJI_RE, _CODE_RE):
        text = pattern.sub(" ", text)
    return " ".join(text.split())


def _is_shorthand(cleaned: str) -> bool:
    """True when `cleaned` has no words, or at least 75% of them are in SHORTHAND_WORDS."""
    words = re.findall(r"\w+(?:'\w+)*", cleaned)
    known = sum(1 for word in words if word.lower() in SHORTHAND_WORDS)
    return not words or known >= max(1, len(words) * 0.75)


def detect_foreign_language(text: str, settings: GuildSettings) -> Optional[str]:
    """The detected language code if `text` confidently isn't in the server's target language, else None.
    `settings` (the server's snapshot) gives TARGET_LANGUAGE, MIN_TEXT_LENGTH and LANGDETECT_CONFIDENCE_THRESHOLD."""
    cleaned = _clean_for_detection(text)
    if len(cleaned) < settings.MIN_TEXT_LENGTH:
        return None
    if not any(ch.isalpha() for ch in cleaned) or _is_shorthand(cleaned):
        return None
    try:
        probabilities = detect_langs(cleaned)
    except LangDetectException:
        return None
    if not probabilities:
        return None
    top = max(probabilities, key=lambda p: p.prob)
    if same_language(top.lang, settings.TARGET_LANGUAGE) or top.prob < settings.LANGDETECT_CONFIDENCE_THRESHOLD:
        return None
    return top.lang


def _channel_is_watched(channel: Any) -> bool:
    """True if no WATCHED_CHANNEL_IDS are configured, or the channel (or its parent, for a thread) is listed."""
    if not WATCHED_CHANNEL_IDS:
        return True
    return getattr(channel, "id", None) in WATCHED_CHANNEL_IDS or getattr(channel, "parent_id", None) in WATCHED_CHANNEL_IDS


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
    match = _MESSAGE_LINK_RE.search(link.strip())
    if not match:
        return None
    return (int(match.group(1)) if match.group(1) else None), int(match.group(2))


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
