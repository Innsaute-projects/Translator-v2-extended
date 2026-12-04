"""Text helpers: URL and mention patterns, foreign-language detection, durations and truncation."""

import re
from typing import Any, List, Optional, Sequence, Tuple

from langdetect import LangDetectException, detect_langs

from translatebot.config import MAX_LANGUAGE_CHARS, WATCHED_CHANNEL_IDS, _CUSTOM_EMOJI_RE, cfg, same_language


_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_MENTION_RE = re.compile(r"<[@#]!?&?(\d+)>")
_INLINE_EMOJI_RE = re.compile(r"<a?:\w+:\d+>")
_CODE_RE = re.compile(r"```[\s\S]*?```|`[^`]+`")
_MESSAGE_LINK_RE = re.compile(r"(?:channels/[^/]+/(\d+)/)?(\d+)$")

SHORTHAND_WORDS = {
    "gg", "wp", "ez", "afk", "lol", "lmao", "wtf", "ty", "thx", "np", "gl", "xd",
    "hf", "brb", "gtg", "ggwp", "mb", "ns", "tyvm", "tyty", "pls", "plz",
    "ok", "k", "yes", "no", "nice", "rip", "omg", "omw", "idk", "imo", "imho",
    "btw", "asap", "fyi", "irl", "rn", "smh", "tbh", "tbf", "wyd", "wbu",
    "cya", "gn", "gm", "ga", "n1", "nt", "rq", "re", "dc", "ping",
}


def _clean_for_detection(text: str) -> str:
    for pattern in (_URL_RE, _MENTION_RE, _INLINE_EMOJI_RE, _CODE_RE):
        text = pattern.sub(" ", text)
    return " ".join(text.split())


def _is_shorthand(cleaned: str) -> bool:
    words = re.findall(r"\w+(?:'\w+)*", cleaned)
    known = sum(1 for word in words if word.lower() in SHORTHAND_WORDS)
    return not words or known >= max(1, len(words) * 0.75)


def detect_foreign_language(text: str) -> Optional[str]:
    """The detected language code if `text` confidently isn't in the target language, else None."""
    cleaned = _clean_for_detection(text)
    if len(cleaned) < cfg.MIN_TEXT_LENGTH or not any(ch.isalpha() for ch in cleaned) or _is_shorthand(cleaned):
        return None
    try:
        probabilities = detect_langs(cleaned)
    except LangDetectException:
        return None
    if not probabilities:
        return None
    top = max(probabilities, key=lambda p: p.prob)
    if same_language(top.lang, cfg.TARGET_LANGUAGE) or top.prob < cfg.LANGDETECT_CONFIDENCE_THRESHOLD:
        return None
    return top.lang


def _channel_is_watched(channel: Any) -> bool:
    if not WATCHED_CHANNEL_IDS:
        return True
    return getattr(channel, "id", None) in WATCHED_CHANNEL_IDS or getattr(channel, "parent_id", None) in WATCHED_CHANNEL_IDS


def _emoji_key(emoji: str) -> str:
    match = _CUSTOM_EMOJI_RE.match(emoji)
    return f"custom:{match.group(1)}" if match else emoji.replace("️", "")


def _parse_duration(raw: str) -> Optional[float]:
    match = re.fullmatch(r"(\d+)([smhd])", raw.strip().lower())
    if not match:
        return None
    return int(match.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]


def _parse_message_link(link: str) -> Optional[Tuple[Optional[int], int]]:
    """(channel_id or None, message_id) from a message link or a bare message ID."""
    match = _MESSAGE_LINK_RE.search(link.strip())
    if not match:
        return None
    return (int(match.group(1)) if match.group(1) else None), int(match.group(2))


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max(0, max_chars)]
    return text[: max_chars - 3] + "..."


def _normalize_language_arg(raw: Optional[str]) -> Tuple[str, Optional[str]]:
    cleaned = " ".join((raw or "").split()).lower()
    if len(cleaned) > MAX_LANGUAGE_CHARS:
        return cleaned, f"❌ `language` must be {MAX_LANGUAGE_CHARS} characters or fewer."
    return cleaned, None


def _chunk_lines(lines: Sequence[str], limit: int = 4000) -> List[str]:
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
